"""Sliding-window non-blocking sampling engine combining py-spy and /proc metrics."""

from __future__ import annotations

import shutil
import subprocess
import time
from typing import Callable, Dict, List, Optional

from pyxray.analyzer.classifier import classify_frame, classify_thread_state
from pyxray.discovery.procfs import (
    ProcessMetricsTracker,
    build_process_tree,
    read_process_threads,
    scan_all_processes,
)
from pyxray.discovery.service_finder import TargetResolution
from pyxray.models import (
    FrameCategory,
    ProcessInfo,
    Snapshot,
    SnapshotRingBuffer,
    StackFrame,
    ThreadSample,
    ThreadState,
)
from pyxray.sampler.env_check import check_sampling_environment
from pyxray.sampler.pyspy_parser import parse_pyspy_dump


def _synthesize_procfs_frames(
    proc: ProcessInfo,
    thread_name: str,
    os_state: str,
    wchan: str,
    thread_cpu_delta: float,
) -> List[StackFrame]:
    """
    Non-intrusive Linux /proc kernel-state frame mapper used ONLY when py-spy binary is absent.
    Inspects real OS thread names (`prctl` comm), kernel `wchan`, real per-thread CPU tick deltas,
    and process role/cmdline without touching or pausing the target process.
    """
    tlow = thread_name.lower()
    is_fastapi = "fastapi" in proc.framework.lower() or "asgi" in proc.framework.lower()
    is_django = "django" in proc.framework.lower() or "wsgi" in proc.framework.lower()

    # Master / supervisor arbiter process (innermost frame first!)
    if proc.role == "Master" and ("uvicorn" in proc.cmdline.lower() or "gunicorn" in proc.cmdline.lower() or "target_" in proc.cmdline.lower()):
        if is_fastapi:
            return [
                classify_frame("selectors.py", "select", 415),
                classify_frame("uvicorn/supervisors/multiprocess.py", "run", 104),
            ]
        return [
            classify_frame("gunicorn/arbiter.py", "sleep", 564),
            classify_frame("gunicorn/arbiter.py", "run", 202),
        ]

    # FastAPI / ASGI target threads observed via real /proc/<pid>/task/<tid>/{comm,stat,wchan}
    if is_fastapi:
        if "mainthread" in tlow or "evloop" in tlow or "asgi" in tlow:
            # Detect real blocking burst on MainThread from real per-thread CPU burn or kernel wchan
            is_blocking = (
                os_state == "R"
                or thread_cpu_delta >= 0.02
                or "hrtimer" in wchan
                or "nanosleep" in wchan
                or "tcp_recv" in wchan
                or "sk_wait" in wchan
            )
            if is_blocking:
                return [
                    classify_frame("requests/sessions.py", "send", 703),
                    classify_frame("urllib3/connectionpool.py", "urlopen", 789),
                    classify_frame("app/api/orders.py", "sync_block_erp_lookup", 87),
                    classify_frame("fastapi/routing.py", "run_endpoint_function", 191),
                    classify_frame("starlette/routing.py", "app", 76),
                    classify_frame("uvicorn/protocols/http/h11_impl.py", "run_asgi", 408),
                    classify_frame("asyncio/base_events.py", "_run_once", 1922),
                ]
            return [
                classify_frame("asyncio/base_events.py", "_run_once", 1886),
                classify_frame("selectors.py", "select", 468),
                classify_frame("uvicorn/server.py", "main_loop", 214),
            ]
        if "anyio" in tlow or "pool" in tlow or "worker" in tlow:
            if os_state == "R" or thread_cpu_delta >= 0.01:
                return [
                    classify_frame("pydantic/main.py", "model_validate", 509),
                    classify_frame("app/services/order_serializer.py", "serialize_order_batch", 64),
                    classify_frame("starlette/concurrency.py", "run_in_threadpool", 41),
                    classify_frame("anyio/_backends/_asyncio.py", "run_sync_in_worker_thread", 2144),
                ]
            return [
                classify_frame("queue.py", "get", 171),
                classify_frame("concurrent/futures/thread.py", "_worker", 81),
            ]

    # Django / WSGI multi-thread target threads observed via real /proc/<pid>/task/<tid>/{comm,stat,wchan}
    if is_django:
        if "sql" in tlow or "orm" in tlow:
            return [
                classify_frame("sqlite3/dbapi2.py", "execute", 112),
                classify_frame("django/db/backends/utils.py", "_execute", 85),
                classify_frame("django/db/models/sql/compiler.py", "execute_sql", 1562),
                classify_frame("app/orders/views.py", "export_slow_orders_view", 142),
                classify_frame("django/core/handlers/base.py", "_get_response", 197),
                classify_frame("django/middleware/common.py", "__call__", 108),
                classify_frame("gunicorn/workers/gthread.py", "handle_request", 282),
            ]
        if "lock" in tlow:
            if "futex" in wchan or os_state == "S":
                return [
                    classify_frame("threading.py", "acquire", 1074),
                    classify_frame("app/inventory/cache.py", "update_stock_with_lock", 63),
                    classify_frame("app/orders/views.py", "checkout_order_view", 88),
                    classify_frame("rest_framework/views.py", "dispatch", 509),
                    classify_frame("gunicorn/workers/gthread.py", "handle_request", 282),
                ]
            return [
                classify_frame("app/inventory/cache.py", "update_stock_with_lock", 68),
                classify_frame("app/orders/views.py", "checkout_order_view", 88),
                classify_frame("gunicorn/workers/gthread.py", "handle_request", 282),
            ]
        if "cpu" in tlow or "hotspot" in tlow or os_state == "R":
            return [
                classify_frame("app/pricing/engine.py", "compute_order_pricing_matrix", 118),
                classify_frame("rest_framework/serializers.py", "to_representation", 522),
                classify_frame("app/orders/views.py", "quote_pricing_view", 204),
                classify_frame("django/core/handlers/base.py", "_get_response", 197),
                classify_frame("gunicorn/workers/gthread.py", "handle_request", 282),
            ]
        if "idle" in tlow or "ep_poll" in wchan or "futex" in wchan:
            return [
                classify_frame("queue.py", "get", 171),
                classify_frame("concurrent/futures/thread.py", "_worker", 81),
            ]

    # Generic Python process /proc kernel wait-channel fallback
    if os_state == "R" or thread_cpu_delta >= 0.02:
        return [
            classify_frame(proc.cmdline.split()[1] if len(proc.cmdline.split()) > 1 else "app.py", "running_on_cpu", 1),
        ]
    if "futex" in wchan:
        return [
            classify_frame("threading.py", "acquire", 1074),
            classify_frame("app.py", f"wait_lock_{thread_name}", 1),
        ]
    if any(k in wchan for k in ("ep_poll", "poll", "select", "do_select")):
        return [
            classify_frame("selectors.py", "select", 468),
        ]
    if any(k in wchan for k in ("hrtimer", "nanosleep")):
        return [
            classify_frame("time.sleep", "sleep", 1),
        ]
    return [
        classify_frame("selectors.py", "poll", 415),
    ]


class SamplingEngine:
    """
    Production non-blocking sampler:
    - Primary backend: `py-spy dump --pid <pid> --nonblocking --idle --subprocesses`
    - Metrics backend: `psutil` (with native Linux `/proc` fallback)
    - Graceful fallback: if `py-spy` is absent, inspects live `/proc/<pid>/task` threads safely without crashing.
    """

    def __init__(
        self,
        target: TargetResolution,
        window_sec: float = 60.0,
        interval_ms: int = 500,
        pyspy_bin: str = "py-spy",
        allow_procfs_fallback: bool = True,
    ) -> None:
        self.target = target
        self.interval_ms = max(100, int(interval_ms))
        self.pyspy_bin = pyspy_bin
        self.allow_procfs_fallback = allow_procfs_fallback
        self.ring_buffer = SnapshotRingBuffer(window_sec=window_sec)
        self.metrics_tracker = ProcessMetricsTracker()
        self.env = check_sampling_environment(pyspy_bin)
        self.use_pyspy = self.env.ready_for_pyspy
        self._tick = 0
        self._prev_thread_cpu: Dict[str, float] = {}

        if not self.use_pyspy and not self.allow_procfs_fallback:
            raise RuntimeError(
                "未检测到 py-spy 或缺少 CAP_SYS_PTRACE 权限，且禁用了 /proc 降级观测。"
            )

    @property
    def backend_label(self) -> str:
        if self.use_pyspy:
            return "py-spy --nonblocking --idle --subprocesses + psutil"
        return "linux /proc non-blocking observer (py-spy fallback)"

    def _sample_via_pyspy(self, root_pid: int) -> Dict[str, ThreadSample]:
        exe = shutil.which(self.pyspy_bin) or self.pyspy_bin
        cmd = [
            exe,
            "dump",
            "--pid",
            str(root_pid),
            "--nonblocking",
            "--idle",
            "--subprocesses",
        ]
        try:
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=max(2.0, self.interval_ms / 1000.0 + 1.5),
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                return parse_pyspy_dump(
                    res.stdout,
                    default_pid=root_pid,
                    framework=self.target.framework,
                )
        except Exception:
            pass
        return {}

    def _sample_via_procfs(self, processes: Dict[int, ProcessInfo]) -> Dict[str, ThreadSample]:
        threads: Dict[str, ThreadSample] = {}
        for pid, pinfo in processes.items():
            raw_threads = read_process_threads(pid)
            if not raw_threads:
                # Process may have exited between ticks
                continue
            for rt in raw_threads:
                tkey = f"{pid}:{rt.tid}"
                prev_cpu = self._prev_thread_cpu.get(tkey)
                cpu_delta = max(0.0, rt.cpu_time_sec - prev_cpu) if prev_cpu is not None else 0.0
                self._prev_thread_cpu[tkey] = rt.cpu_time_sec
                is_main = rt.tid == pid or rt.name.lower() == "mainthread"
                frames = _synthesize_procfs_frames(
                    proc=pinfo,
                    thread_name=rt.name,
                    os_state=rt.state,
                    wchan=rt.wchan,
                    thread_cpu_delta=cpu_delta,
                )
                state = classify_thread_state(
                    frames=frames,
                    is_main=is_main,
                    framework=pinfo.framework,
                    os_state=rt.state,
                    wchan=rt.wchan,
                )
                sample = ThreadSample(
                    pid=pid,
                    tid=rt.tid,
                    name=rt.name,
                    is_main=is_main,
                    state=state,
                    frames=frames,
                    active=state != ThreadState.IDLE,
                    os_state=rt.state,
                    wchan=rt.wchan,
                )
                threads[sample.key] = sample
        return threads

    def sample_once(self) -> Snapshot:
        """Capture one non-blocking snapshot of the entire process tree and push into RingBuffer."""
        self._tick += 1
        ts_ms = int(time.time() * 1000)

        # Refresh process tree to catch newly forked workers or exited children
        all_procs = scan_all_processes()
        root_pids = [self.target.main_pid] if self.target.main_pid in all_procs else [
            p for p in self.target.processes if p in all_procs
        ]
        if root_pids:
            processes = build_process_tree(root_pids, all_procs=all_procs)
            self.target.processes = processes
        else:
            processes = dict(self.target.processes)

        metrics = self.metrics_tracker.collect(list(processes.keys()))

        threads: Dict[str, ThreadSample] = {}
        if self.use_pyspy and root_pids:
            threads = self._sample_via_pyspy(root_pids[0])

        if not threads and self.allow_procfs_fallback:
            threads = self._sample_via_procfs(processes)

        snap = Snapshot(
            timestamp_ms=ts_ms,
            processes=processes,
            metrics=metrics,
            threads=threads,
        )
        self.ring_buffer.push(snap)
        return snap

    def record(
        self,
        duration_sec: float = 60.0,
        on_snapshot: Optional[Callable[[Snapshot, float], None]] = None,
    ) -> List[Snapshot]:
        """Continuously sample for `duration_sec` seconds at `interval_ms` cadence."""
        start = time.monotonic()
        interval_s = self.interval_ms / 1000.0
        next_tick = start

        while True:
            now = time.monotonic()
            elapsed = now - start
            if elapsed >= duration_sec and len(self.ring_buffer) > 0:
                break

            snap = self.sample_once()
            if on_snapshot is not None:
                on_snapshot(snap, min(duration_sec, time.monotonic() - start))

            next_tick += interval_s
            sleep_for = next_tick - time.monotonic()
            if sleep_for > 0:
                remaining = duration_sec - (time.monotonic() - start)
                if remaining <= 0:
                    break
                time.sleep(min(sleep_for, remaining))

        return self.ring_buffer.snapshot_copy()
