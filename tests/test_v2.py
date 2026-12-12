"""Cross-platform regression tests use synthetic data or a process owned by this test."""

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from pyxray.analyzer.rules import analyze_snapshots
from pyxray.cli import main
from pyxray.demo_presets import build_django_60s_snapshots
from pyxray.discovery.procfs import RawProcess
from pyxray.discovery.service_finder import discover_all_services, resolve_target
from pyxray.models import ProcessMetrics, Snapshot, StackFrame, ThreadSample, ThreadState
from pyxray.report.generator import engine_report, redacted, render_page, serialize_report_json
from pyxray.report.library import DEMOS, Library, demo, validate
from pyxray.sampler.engine import SamplingEngine, TargetExited
from pyxray.sampler.pyspy_parser import parse_pyspy_dump, parse_pyspy_json
from pyxray.sampler.sources import SourceStore
from pyxray.server import create_app
from pyxray.session import Session, update


class SamplerTests(unittest.TestCase):
    def setUp(self):
        self.procs = {42: RawProcess(42, 1, "python", "python api.py", created=100)}
        self.target = resolve_target(pid=42, all_procs=self.procs)

    def test_sibling_of_sampler_is_discoverable(self):
        procs = {
            **self.procs,
            5000: RawProcess(5000, 42, "pyxray.exe", ""),
            5001: RawProcess(5001, 5000, "python", "python -m pyxray serve"),
            5002: RawProcess(5002, 42, "python", "python orders.py"),
        }
        with (
            patch("pyxray.discovery.service_finder.os.getpid", return_value=5001),
            patch("pyxray.discovery.service_finder.list_systemd_python_services", return_value=[]),
            patch("pyxray.discovery.service_finder.list_supervisor_python_services", return_value=[]),
        ):
            services = discover_all_services(all_procs=procs)
        self.assertEqual([s.main_pid for s in services], [5002])

    def test_systemd_discovery_batches_properties(self):
        from pyxray.discovery.systemd import list_systemd_python_services

        calls = []

        def run(args):
            calls.append(args)
            if args[1] == "list-units":
                return 0, "shop.service loaded active\njob.service loaded active\n", ""
            return 0, "MainPID=42\nId=shop.service\nControlGroup=\n\nId=job.service\nMainPID=99\n", ""

        services = list_systemd_python_services(run, self.procs)
        self.assertEqual(len(calls), 2)
        self.assertEqual([s["service_name"] for s in services], ["shop.service"])
        self.assertIn("job.service", calls[1])

    def test_windows_paths_and_thread_ids(self):
        name = r"C:\user files\api (2)\orders.py"
        raw = [
            dict(
                pid=42,
                thread_id=214,
                os_thread_id=215,
                thread_name="MainThread",
                active=True,
                frames=[dict(name="price", filename=name, line=7)],
            )
        ]
        th = parse_pyspy_json(json.dumps(raw), 42, "Python")["42:215"]
        self.assertTrue(th.is_main)
        self.assertEqual(th.frames[0].filename, "C:/user files/api (2)/orders.py")
        legacy = parse_pyspy_dump(f'Thread 215 (active): "MainThread"\n    price ({name}:7)', 42)
        self.assertEqual(legacy[th.key].frames, th.frames)

    def test_process_refresh_and_strict_errors(self):
        engine = SamplingEngine(self.target)
        self.addCleanup(engine.close)

        def read(p):
            return {}, None

        with (
            patch("pyxray.sampler.engine.scan_all_processes", return_value=self.procs) as scan,
            patch.object(engine.metrics_tracker, "collect", return_value={}),
            patch.object(engine, "_read", read),
        ):
            self.assertEqual(len(engine.sample_once().processes), 1)
            scan.assert_called_once()
            self.procs[43] = RawProcess(43, 42, "python", "python worker.py", created=110)
            self.assertEqual(len(engine.sample_once().processes), 2)
            self.procs.pop(43)
            self.assertEqual(len(engine.sample_once().processes), 1)
            self.procs[42].created = 999
            with self.assertRaises(TargetExited):
                engine.sample_once()
        with self.assertRaises(RuntimeError):
            SamplingEngine(self.target, pyspy_bin="__absent_pyspy__", allow_procfs_fallback=False)

    def test_record_shorter_than_interval(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = SamplingEngine(self.target, interval_ms=3000)
            lib = Library(folder)
            session = Session(engine, lib)
            with (
                patch("pyxray.sampler.engine.scan_all_processes", return_value=self.procs),
                patch.object(engine.metrics_tracker, "collect", return_value={42: ProcessMetrics(42)}),
                patch.object(engine, "_read", return_value=({}, "42 permission")),
            ):
                session.thread.start()
                try:
                    session.start_record(0.15, True)
                    timeout = time.monotonic() + 2
                    while not session.report and time.monotonic() < timeout:
                        time.sleep(0.02)
                    self.assertIsNotNone(session.report)
                    self.assertTrue(session.status()["running"])
                    result = lib.read(session.report)
                    self.assertTrue(result["meta"]["redacted"])
                    self.assertEqual(len(result["snapshots"]), 1)
                    self.assertIsNone(result["snapshots"][0]["p"]["42"][0])
                finally:
                    session.stop()
            self.assertFalse(session.thread.is_alive())

    def test_permission_and_timeout_do_not_create_fake_stacks(self):
        engine = SamplingEngine(self.target)
        self.addCleanup(engine.close)
        engine.env = replace(engine.env, pyspy_path="py-spy")
        denied = subprocess.CompletedProcess([], 1, b"", b"Access denied")
        with (
            patch("pyxray.sampler.engine.os_threads", return_value=[]),
            patch("subprocess.run", return_value=denied) as run,
        ):
            self.assertEqual(engine._read(self.target.processes[42]), ({}, "42 permission"))
            self.assertNotIn("--idle", run.call_args.args[0])
            self.assertNotIn("--locals", run.call_args.args[0])
            self.assertIn("--nonblocking", run.call_args.args[0])
            run.side_effect = subprocess.TimeoutExpired([], 1)
            self.assertEqual(engine._read(self.target.processes[42]), ({}, "42 timeout"))
            engine.allow_procfs_fallback = False
            with self.assertRaisesRegex(RuntimeError, "timeout"):
                engine._read(self.target.processes[42])

    def test_live_target_exit_and_missing_sampler(self):
        child = subprocess.Popen(
            [sys._base_executable, "-c", "import sys;sys.stdin.read()"], stdin=subprocess.PIPE
        )
        try:
            target = resolve_target(pid=child.pid)
            engine = SamplingEngine(target, pyspy_bin="__missing_sampler__")
            self.addCleanup(engine.close)
            snap = engine.sample_once()
            self.assertIn(child.pid, snap.metrics)
            self.assertTrue(snap.errors)
            self.assertTrue(all(not th.frames for th in snap.threads.values()))
            child.communicate(timeout=5)
            with self.assertRaises(TargetExited):
                engine.sample_once()
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=5)

    def test_no_pss_or_stacks(self):
        sample = Snapshot(
            100, self.target.processes, {42: ProcessMetrics(42, rss_mb=540)}, {}, errors=("42 permission",)
        )
        data = serialize_report_json([sample], "fixture", "pid", "Python", "python", 500, "OS only")
        self.assertEqual(data["diagnostics"]["healthLevel"], "unknown")
        self.assertIsNone(data["memory"]["summary"]["realPssMb"])
        self.assertIsNone(data["snapshots"][0]["p"]["42"][6])
        self.assertEqual(data["meta"]["quality"]["partial"], 1)

    def test_analysis_is_pure(self):
        snaps = build_django_60s_snapshots(1000)
        before = [t.state for s in snaps for t in s.threads.values()]
        analyze_snapshots(snaps, "Django", "gunicorn")
        self.assertEqual(before, [t.state for s in snaps for t in s.threads.values()])
        with self.assertRaises(TypeError):
            snaps[0].threads["test"] = None

    @unittest.skipUnless(os.environ.get("PYXRAY_REAL_TESTS") == "1", "requires local process access")
    def test_own_multithread_multiprocess(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "orders.py"
            path.write_text("""import subprocess, sys, time, threading
if len(sys.argv)==1:
    child=subprocess.Popen([sys.executable,__file__,'worker'])
    try:
        child.wait(timeout=18)
    finally:
        if child.poll() is None: child.terminate()
else:
    threading.Thread(target=time.sleep,args=(7,),daemon=True).start()
    time.sleep(6)
""")
            p = subprocess.Popen([sys._base_executable, str(path)])
            try:
                time.sleep(0.6)
                engine = SamplingEngine(
                    resolve_target(pid=p.pid), source_roots=[folder], allow_procfs_fallback=False
                )
                samples = engine.record(1.1)
                data = engine_report(engine, samples)
                self.assertGreaterEqual(data["meta"]["processCount"], 2)
                self.assertGreaterEqual(len(data["threads"]), 3)
                self.assertEqual(len(data["sources"]), 1)
                self.assertIsNone(p.poll())
                validate(data)
                self.assertIsNone(data["snapshots"][0]["p"][str(p.pid)][0])
                self.assertIsNotNone(data["snapshots"][-1]["p"][str(p.pid)][0])
                for sample in samples:
                    self.assertFalse(sample.errors)
                    for metric in sample.metrics.values():
                        self.assertGreater(metric.rss_mb, 0)
                        if sys.platform.startswith("linux"):
                            self.assertIsNotNone(metric.pss_mb)
                        elif os.name == "nt":
                            self.assertIsNone(metric.pss_mb)
                            self.assertIsNotNone(metric.open_fds)
            finally:
                p.wait(timeout=20)


class ReportTests(unittest.TestCase):
    def test_all_demo_hotspots_and_findings_resolve(self):
        for name in DEMOS:
            data = validate(copy.deepcopy(demo(name)))
            self.assertTrue(data["meta"]["demo"])
            self.assertEqual(data["schemaVersion"], "2.0")
            for h in data["diagnostics"]["hotspots"]:
                a, b, n, *_ = data["frames"][h["frameId"]]
                self.assertEqual(
                    (data["strings"][a], data["strings"][b], n), (h["file"], h["func"], h["line"])
                )
            for f in data["diagnostics"]["findings"]:
                ev = f["evidence"]
                snap = data["snapshots"][ev["index"]]
                if f["affectedThread"]:
                    self.assertIn(ev["frameId"], snap["th"][f["affectedThread"]][1])
                self.assertIn(str(f["affectedPid"]), snap["p"])
            for snap in data["snapshots"]:
                for digest in snap["sources"].values():
                    self.assertIn(digest, data["sources"])

    def test_allowed_paths_and_file_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "code"
            root.mkdir()
            src = root / "price.py"
            src.write_text("a=1")
            outside = root.parent / "excluded.py"
            outside.write_text("test=1")
            other = root / "config.txt"
            other.write_text("test=1")
            link = root / "alias.py"
            try:
                link.symlink_to(outside)
            except OSError:
                pass
            frames = [
                StackFrame(str(f), "fn", 1)
                for f in [src, outside, other, link, root / ".." / "excluded.py"]
            ]
            th = ThreadSample(1, 1, "MainThread", True, ThreadState.CPU_RUNNING, frames)
            self.assertEqual(SourceStore().snapshot({th.key: th}), {})
            store = SourceStore([root])
            original = store.snapshot({th.key: th})
            self.assertEqual(set(original), {str(src)})
            src.write_text("a=1234")
            newer = store.snapshot({th.key: th})
            self.assertNotEqual(original[str(src)].digest, newer[str(src)].digest)

    def test_reject_directory_redirect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "code"
            root.mkdir()
            outside = Path(tmp) / "external"
            outside.mkdir()
            (outside / "private.py").write_text("pass")
            link = root / "redirect"
            if os.name == "nt":
                import _winapi

                _winapi.CreateJunction(str(outside), str(link))
            else:
                link.symlink_to(outside, target_is_directory=True)
            f = StackFrame(str(link / "private.py"), "main", 1)
            th = ThreadSample(1, 1, "MainThread", True, ThreadState.CPU_RUNNING, [f])
            self.assertEqual(SourceStore([root]).snapshot({th.key: th}), {})

    def test_cli_confirmation_and_redaction(self):
        with patch("sys.stdin.isatty", return_value=False), patch("pyxray.cli.resolve_target") as resolve:
            self.assertEqual(main(["record", "--pid", "123"]), 2)
            resolve.assert_not_called()
        report = copy.deepcopy(demo(DEMOS[0]))
        report["processes"][0].update(cmdline="--key TEST_ONLY", argv=["--key", "TEST_ONLY"])
        clean = redacted(report)
        self.assertNotIn("TEST_ONLY", json.dumps(clean))
        self.assertFalse(clean["sources"])
        self.assertTrue(report["sources"])
        self.assertIn("TEST_ONLY", json.dumps(report))

    def test_safe_script_and_legacy_repair(self):
        report = copy.deepcopy(demo(DEMOS[0]))
        report["meta"]["serviceName"] = "</script><img src=x>&\u2028"
        self.assertNotIn("</script><img", render_page(report))
        report["schemaVersion"] = "1.0"
        h = report["diagnostics"]["hotspots"][0]
        correct = h["frameId"]
        h["frameId"] = 99999
        validate(report)
        self.assertEqual(h["frameId"], correct)
        report["snapshots"][0]["th"]["0"] = [1, [9999], 1]
        with self.assertRaises(ValueError):
            validate(report)

    def test_sync_then_incremental(self):
        current = demo(DEMOS[0])
        self.assertIn("full", update(None, current))
        old = {**current, "meta": {**current["meta"], "endTimeMs": current["snapshots"][-2]["ts"]}}
        delta = update(old, current)["delta"]
        self.assertEqual(delta["snapshots"], current["snapshots"][-1:])
        self.assertNotIn("frames", delta)
        self.assertFalse(delta["sources"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = create_app(tmp.name)
        self.client = TestClient(self.app, base_url="http://127.0.0.1:3000")
        self.addCleanup(self.client.close)
        root = self.client.get("/")
        token = re.search('name="session" content="([^"]+)"', root.text)[1]
        self.auth = {"X-Pyxray": token}

    def test_local_only_and_confirmation(self):
        endpoint = "/api/v1/reports"
        self.assertEqual(self.client.get(endpoint).status_code, 403)
        self.assertEqual(self.client.get("/", headers={"Host": "bad.invalid"}).status_code, 403)
        self.assertEqual(
            self.client.get(endpoint, headers={**self.auth, "Origin": "https://bad.invalid"}).status_code,
            403,
        )
        url = endpoint + "/" + DEMOS[0] + "/export"
        self.assertEqual(self.client.post(url, headers=self.auth, json={}).status_code, 422)
        self.assertEqual(self.client.post(url, headers=self.auth, json={"confirm": True}).status_code, 200)
        out = self.client.post(url, headers=self.auth, json={"format": "json", "redact": True})
        self.assertEqual(out.json()["sources"], {})

    def test_socket_requires_token_and_browser_origin(self):
        from starlette.websockets import WebSocketDisconnect

        url = "ws://127.0.0.1:3000/api/v1/session/unknown/stream"
        for token, origin in [
            ("bad", "http://127.0.0.1:3000"),
            (self.auth["X-Pyxray"], "https://bad.invalid"),
        ]:
            with (
                self.assertRaises(WebSocketDisconnect),
                self.client.websocket_connect(url, subprotocols=[token], headers={"Origin": origin}),
            ):
                self.fail("Untrusted WebSocket connection")

    def test_import_read_delete(self):
        path = "/api/v1/reports"
        self.client.headers.update(self.auth)
        self.assertEqual(self.client.post(path, json={}).status_code, 400)
        report = demo(DEMOS[1])
        result = self.client.post(path, json=report)
        key = result.json()["id"]
        self.assertEqual(len(self.client.get(path).json()), 1)
        base = path + "/" + key
        self.assertEqual(self.client.get(base).json(), report)
        digest = next(iter(report["sources"]))
        self.assertEqual(self.client.get(base + "/sources/" + digest).text, report["sources"][digest])
        self.assertEqual(self.client.delete(base).status_code, 200)
        self.assertEqual(self.client.get(base).status_code, 404)
        self.assertEqual(self.client.delete(path + "/" + DEMOS[0]).status_code, 404)
