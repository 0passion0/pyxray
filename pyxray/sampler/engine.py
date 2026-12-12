"""One discovery pass per tick, with isolated, bounded non-blocking stack reads."""

import math
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from pyxray.analyzer.classifier import classify_thread_state
from pyxray.discovery.procfs import (
    ProcessMetricsTracker,
    build_process_tree,
    is_python_cmdline,
    psutil,
    read_process_threads,
    scan_all_processes,
)
from pyxray.models import Snapshot, SnapshotRingBuffer, ThreadSample, ThreadState
from pyxray.sampler.env_check import check_sampling_environment
from pyxray.sampler.pyspy_parser import parse_pyspy_json
from pyxray.sampler.sources import SourceStore


class TargetExited(RuntimeError):
    pass


def os_threads(pid):
    if os.name == "nt" and psutil:
        try:
            for row in psutil.Process(pid).threads():
                yield ThreadSample(
                    pid, row.id, f"Thread-{row.id}", False, ThreadState.UNKNOWN, active=False, os_state="?"
                )
        except psutil.Error:
            pass
        return
    for t in read_process_threads(pid):
        state = classify_thread_state([], t.tid == pid, "", t.state, t.wchan)
        if state == ThreadState.IDLE and not t.wchan.strip("0"):
            state = ThreadState.UNKNOWN
        yield ThreadSample(pid, t.tid, t.name, t.tid == pid, state, (), t.state == "R", t.state, t.wchan)


class SamplingEngine:
    def __init__(
        self,
        target,
        window_sec=60.0,
        interval_ms=500,
        pyspy_bin="py-spy",
        allow_procfs_fallback=True,
        source_roots=(),
    ):
        self.target = target
        self.interval_ms = max(100, int(interval_ms))
        self.allow_procfs_fallback = allow_procfs_fallback
        self.ring_buffer = SnapshotRingBuffer(
            window_sec, max(2, math.ceil(window_sec * 1000 / self.interval_ms) + 1)
        )
        self.env = check_sampling_environment(pyspy_bin)
        self.metrics_tracker = ProcessMetricsTracker()
        self.sources = SourceStore(source_roots)
        self.roots = {p.pid: p.created for p in target.processes.values() if p.ppid not in target.processes}
        self.identities = {p.pid: p.created for p in target.processes.values()}
        self._last = None
        self._timestamp = 0
        self._epoch = time.time() - time.perf_counter()
        if not self.env.ready_for_pyspy and not allow_procfs_fallback:
            raise RuntimeError("py-spy unavailable")
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="stack")

    @property
    def backend_label(self):
        return "py-spy + OS" if self.env.ready_for_pyspy else "OS only"

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)

    def _read(self, p):
        error = "missing"
        if self.env.ready_for_pyspy:
            try:
                result = subprocess.run(
                    [
                        self.env.pyspy_path,
                        "dump",
                        "--nonblocking",
                        "--json",
                        "--full-filenames",
                        "--pid",
                        str(p.pid),
                    ],
                    capture_output=True,
                    timeout=2.0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if result.returncode == 0:
                    threads = parse_pyspy_json(result.stdout, p.pid, p.framework)
                    if any(t.frames for t in threads.values()):
                        return threads, None
                    error = "empty"
                else:
                    error = (
                        "permission"
                        if any(
                            x in result.stderr.lower()
                            for x in (b"permission", b"denied", b"access", b"operation not permitted")
                        )
                        else "dump_failed"
                    )
            except subprocess.TimeoutExpired:
                error = "timeout"
            except (KeyError, ValueError, AttributeError, TypeError):
                error = "invalid_dump"
            except OSError:
                error = "unavailable"
        if not self.allow_procfs_fallback:
            raise RuntimeError(f"py-spy PID {p.pid} {error}")
        return {t.key: t for t in os_threads(p.pid)}, f"{p.pid} {error}"

    def sample_once(self):
        start = time.perf_counter()
        ts = max(self._timestamp + 1, int((self._epoch + start) * 1000))
        self._timestamp = ts
        procs = scan_all_processes(next(iter(self.roots)) if len(self.roots) == 1 else tuple(self.roots))
        self.roots = {
            pid: born for pid, born in self.roots.items() if pid in procs and procs[pid].created == born
        }
        if not self.roots:
            raise TargetExited("Target exited or PID changed")
        tree = build_process_tree(list(self.roots), all_procs=procs)
        # Never merge two different processes into one historical PID.
        for pid, p in tree.items():
            if self.identities.setdefault(pid, p.created) != p.created:
                raise TargetExited(f"PID {pid} reused")
        self.target.processes = tree
        metrics = self.metrics_tracker.collect(tree, procs)
        launchers = set()
        if os.name == "nt":
            for p in tree.values():
                parent = tree.get(p.ppid)
                if (
                    parent
                    and parent.argv
                    and p.argv
                    and parent.argv[1:] == p.argv[1:]
                    and parent.argv[0] != p.argv[0]
                    and parent.name.lower().startswith("python")
                    and p.name.lower().startswith("python")
                ):
                    launchers.add(parent.pid)
        targets = [
            p
            for p in tree.values()
            if p.pid not in launchers and (p.pid in self.roots or is_python_cmdline(p.cmdline, p.name))
        ]
        errors = [f"{pid} metrics_unavailable" for pid in tree if pid not in metrics]
        threads = {}
        for part, err in self.pool.map(self._read, targets):
            threads.update(part)
            if err:
                errors.append(err)
        if not targets and not self.allow_procfs_fallback:
            raise RuntimeError("No Python target")
        sources = self.sources.snapshot(threads)
        dropped = max(0, round((start - self._last) * 1000 / self.interval_ms) - 1) if self._last else 0
        self._last = start
        snap = Snapshot(
            ts,
            tree,
            metrics,
            threads,
            round((time.perf_counter() - start) * 1000, 2),
            dropped,
            tuple(errors),
            sources,
        )
        self.ring_buffer.push(snap)
        return snap

    def record(self, duration_sec=60.0, on_snapshot=None):
        start = time.perf_counter()
        deadline = start + duration_sec
        try:
            while time.perf_counter() < deadline or not len(self.ring_buffer):
                tick = time.perf_counter()
                try:
                    snap = self.sample_once()
                except TargetExited:
                    if not len(self.ring_buffer):
                        raise
                    break
                if on_snapshot:
                    on_snapshot(snap, time.perf_counter() - start)
                time.sleep(max(0, min(deadline, tick + self.interval_ms / 1000) - time.perf_counter()))
        finally:
            self.close()
        return self.ring_buffer.snapshot_copy()
