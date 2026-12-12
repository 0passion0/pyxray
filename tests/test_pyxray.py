"""Comprehensive unit & integration tests for pyxray."""

from __future__ import annotations

import os
import tempfile
import unittest

from pyxray.analyzer.rules import analyze_snapshots
from pyxray.demo_presets import build_django_60s_snapshots, build_fastapi_60s_snapshots
from pyxray.discovery.procfs import RawProcess
from pyxray.discovery.supervisor import (
    discover_supervisor_program,
    match_supervisor_entries,
    parse_supervisorctl_status,
)
from pyxray.discovery.systemd import discover_systemd_service, parse_systemctl_show_output
from pyxray.models import (
    FrameCategory,
    SnapshotRingBuffer,
    build_compact_payload,
)
from pyxray.report.generator import generate_html_report
from pyxray.sampler.env_check import check_sampling_environment, format_env_diagnostics_text
from pyxray.sampler.pyspy_parser import parse_pyspy_dump


class TestPyXrayCore(unittest.TestCase):
    def test_ring_buffer_sliding_window(self) -> None:
        snaps = build_fastapi_60s_snapshots(1_700_000_000_000)
        buf = SnapshotRingBuffer(window_sec=10.0)
        for s in snaps:
            buf.push(s)
        kept = buf.snapshot_copy()
        self.assertGreaterEqual(len(kept), 19)
        self.assertLessEqual(len(kept), 22)
        span_ms = kept[-1].timestamp_ms - kept[0].timestamp_ms
        self.assertLessEqual(span_ms, 10_500)

    def test_compact_encoder_compression_ratio(self) -> None:
        snaps = build_fastapi_60s_snapshots(1_700_000_000_000)
        diag = analyze_snapshots(snaps, "FastAPI / ASGI", "uvicorn")
        payload = build_compact_payload(
            snaps, diag, "orders-fastapi.service", "systemd", "FastAPI / ASGI", "uvicorn", 500, "py-spy"
        )
        stats = payload["meta"]["compressionStats"]
        self.assertGreater(stats["rawFrameRefs"], 1000)
        self.assertLess(stats["uniqueFrames"], 50)
        self.assertLess(stats["compressionRatio"], 0.05)

    def test_systemd_discovery_with_mock_and_cgroup(self) -> None:
        mock_procs = {
            500: RawProcess(500, 1, "uvicorn", "python3 -m uvicorn app.main:app --workers 2"),
            501: RawProcess(501, 500, "uvicorn", "python3 -m uvicorn app.main:app --worker 1"),
            502: RawProcess(502, 500, "uvicorn", "python3 -m uvicorn app.main:app --worker 2"),
        }
        main_pid, cg = parse_systemctl_show_output("500\n/system.slice/my_fastapi.service\n")
        self.assertEqual(main_pid, 500)
        self.assertEqual(cg, "/system.slice/my_fastapi.service")

        def mock_cmd(args):
            return (0, "500\n/system.slice/my_fastapi.service\n", "")

        unit, tree = discover_systemd_service("my_fastapi", run_cmd=mock_cmd, all_procs=mock_procs)
        self.assertEqual(unit.service_name, "my_fastapi.service")
        self.assertEqual(len(tree), 3)
        self.assertEqual(tree[500].role, "Master")
        self.assertEqual(tree[501].role, "Worker")
        self.assertEqual(tree[502].role, "Worker")
        self.assertEqual(tree[500].framework, "FastAPI / ASGI")

    def test_supervisor_group_discovery(self) -> None:
        status_out = (
            "myapi:myapi_00                   RUNNING   pid 810, uptime 2:10:11\n"
            "myapi:myapi_01                   RUNNING   pid 811, uptime 2:10:11\n"
            "other_worker                     STOPPED   Not started\n"
        )
        entries = parse_supervisorctl_status(status_out)
        self.assertEqual(len(entries), 3)
        matched = match_supervisor_entries(entries, "myapi:*")
        self.assertEqual([e.pid for e in matched], [810, 811])

        mock_procs = {
            810: RawProcess(810, 1, "gunicorn", "gunicorn myapi.wsgi:application"),
            811: RawProcess(811, 1, "gunicorn", "gunicorn myapi.wsgi:application"),
            820: RawProcess(820, 810, "gunicorn", "gunicorn: worker"),
        }
        _, tree = discover_supervisor_program(
            "myapi:*",
            run_cmd=lambda _a: (0, status_out, ""),
            all_procs=mock_procs,
        )
        self.assertEqual(set(tree.keys()), {810, 811, 820})
        self.assertEqual(tree[810].framework, "Django / WSGI")

    def test_pyspy_dump_parser(self) -> None:
        sample = """
Process 20411: python3 -m uvicorn app.main:app --workers 2
Python v3.11.2 (/usr/bin/python3.11)

Thread 0x7f1a2c3b4700 (active): "MainThread"
    send (requests/sessions.py:703)
    sync_block_erp_lookup (app/api/orders.py:87)
    run_endpoint_function (fastapi/routing.py:191)
    _run_once (asyncio/base_events.py:1922)
Thread 20421 (idle): "AnyIO-Worker-1"
    get (queue.py:171)
    _worker (concurrent/futures/thread.py:81)
"""
        parsed = parse_pyspy_dump(sample, default_pid=20411, framework="FastAPI / ASGI")
        self.assertEqual(len(parsed), 2)
        main_th = next(t for t in parsed.values() if t.is_main)
        self.assertEqual(main_th.state.name, "EVENT_LOOP_BLOCKED")
        self.assertEqual(main_th.frames[1].category, FrameCategory.BUSINESS)

    def test_fastapi_and_django_diagnostics(self) -> None:
        fa_snaps = build_fastapi_60s_snapshots(1_700_000_000_000)
        fa_diag = analyze_snapshots(fa_snaps, "FastAPI / ASGI", "uvicorn")
        self.assertEqual(fa_diag.health_level, "critical")
        self.assertTrue(any(f.category == "event_loop_blocking" for f in fa_diag.findings))

        dj_snaps = build_django_60s_snapshots(1_700_000_000_000)
        dj_diag = analyze_snapshots(dj_snaps, "Django / WSGI", "gunicorn")
        self.assertEqual(dj_diag.health_level, "critical")
        cats = {f.category for f in dj_diag.findings}
        self.assertIn("slow_db_io", cats)
        self.assertIn("lock_contention", cats)
        self.assertIn("suspected_stuck", cats)

    def test_standalone_html_zero_cdn_and_safe_json(self) -> None:
        snaps = build_fastapi_60s_snapshots(1_700_000_000_000)
        with tempfile.TemporaryDirectory() as tmp:
            out_html = os.path.join(tmp, "report.html")
            generate_html_report(
                snaps, out_html, "orders-fastapi.service", "systemd", "FastAPI / ASGI", "uvicorn"
            )
            with open(out_html, "r", encoding="utf-8") as f:
                content = f.read()
            # React's SVG XML namespaces and Tailwind's license include inert URLs.
            # User source can also contain URLs. Check actual resources instead.
            self.assertNotRegex(
                content, r'(?i)<(?:link|script|img|iframe)\b[^>]*(?:src|href)=["\x27](?!data:)'
            )
            self.assertNotRegex(content, r'(?i)url\(["\x27]?https?://')
            self.assertIn("default-src 'none'", content)
            self.assertIn('id="pyxray-data"', content)
            self.assertIn("swimlaneCanvas", content)

    def test_env_check_graceful_chinese_diagnostics(self) -> None:
        res = check_sampling_environment("nonexistent_pyspy_bin_xyz")
        self.assertFalse(res.ready_for_pyspy)
        txt = format_env_diagnostics_text(res)
        self.assertIn("pip install py-spy", txt)

    def test_smaps_parser_and_memory_forensics_engine(self) -> None:
        from pyxray.analyzer.memory_rules import analyze_memory_profile
        from pyxray.discovery.memory import parse_smaps_regions, parse_smaps_rollup_text

        rollup_sample = """
7f000000-7f999999 ---p 00000000 00:00 0 [rollup]
Rss:              102400 kB
Pss:               61440 kB
Shared_Clean:      30720 kB
Shared_Dirty:      10240 kB
Private_Clean:      5120 kB
Private_Dirty:     56320 kB
Anonymous:         61440 kB
Swap:                  0 kB
"""
        parsed = parse_smaps_rollup_text(rollup_sample)
        self.assertAlmostEqual(parsed["Rss"], 100.0, places=1)
        self.assertAlmostEqual(parsed["Pss"], 60.0, places=1)
        self.assertAlmostEqual(parsed["Private_Dirty"], 55.0, places=1)

        smaps_sample = """
55f100000000-55f102000000 rw-p 00000000 00:00 0 [heap]
Rss:               20480 kB
Pss:               20480 kB
Private_Dirty:     20480 kB
Shared_Clean:          0 kB
7f8a10000000-7f8a10400000 r-xp 00000000 08:01 999 /usr/lib/libpython3.11.so.1.0
Rss:                8192 kB
Pss:                2048 kB
Private_Dirty:       256 kB
Shared_Clean:       7936 kB
"""
        regions = parse_smaps_regions(smaps_sample)
        self.assertEqual(len(regions), 2)
        self.assertEqual(regions[0].category, "python_heap")
        self.assertAlmostEqual(regions[0].pss_mb, 20.0, places=1)
        self.assertEqual(regions[1].category, "native_so")
        self.assertEqual(regions[1].name, "libpython3.11.so.1.0")

        fa_snaps = build_fastapi_60s_snapshots(1_700_000_000_000)
        fa_mem, fa_findings = analyze_memory_profile(fa_snaps, "FastAPI / ASGI", "uvicorn")
        self.assertLess(fa_mem["summary"]["realPssMb"], fa_mem["summary"]["totalRssMb"])
        self.assertGreater(fa_mem["summary"]["windowDeltaMb"], 10.0)
        self.assertTrue(any(c["patternCode"] == "accumulation" for c in fa_mem["consumers"]))
        self.assertTrue(any(c["patternCode"] == "duplicate_definition" for c in fa_mem["consumers"]))
        self.assertTrue(any(f.category == "memory_accumulation" for f in fa_findings))

        dj_snaps = build_django_60s_snapshots(1_700_000_000_000)
        dj_mem, _ = analyze_memory_profile(dj_snaps, "Django / WSGI", "gunicorn")
        self.assertTrue(any(c["patternCode"] == "duplicate_definition" for c in dj_mem["consumers"]))
        self.assertIsNone(dj_mem["summary"]["duplicateWasteMb"])
        self.assertTrue(dj_mem["summary"]["sharingHypothesis"])


if __name__ == "__main__":
    unittest.main()
