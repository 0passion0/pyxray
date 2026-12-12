"""Platform-specific key handling; sampling continues during save and confirmation."""

import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime

from pyxray.analyzer.classifier import pick_primary_frame
from pyxray.i18n import load_catalog
from pyxray.report.generator import engine_report, redacted, save_payload
from pyxray.sampler.engine import TargetExited


@contextmanager
def _keyboard():
    if os.name == "nt":
        import msvcrt

        yield lambda: msvcrt.getwch() if msvcrt.kbhit() else ""
    else:
        import select
        import termios
        import tty

        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd, termios.TCSANOW)
            yield lambda: sys.stdin.read(1) if select.select([sys.stdin], [], [], 0.08)[0] else ""
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)


def run_watch_tui(engine, args, confirm):
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    stop = threading.Event()
    zh = args.lang == "zh"
    states = load_catalog()["threadStates"]

    def sample():
        count = 0
        try:
            while not stop.is_set():
                start = time.monotonic()
                engine.sample_once()
                count += 1
                if args.max_ticks and count >= args.max_ticks:
                    break
                stop.wait(max(0, start + engine.interval_ms / 1000 - time.monotonic()))
        except TargetExited:
            if not len(engine.ring_buffer):
                raise
        finally:
            stop.set()
            engine.close()

    def save(snaps, path):
        data = engine_report(engine, snaps, args.stuck_threshold)
        save_payload(redacted(data) if args.redact else data, path)
        return path

    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(sample)
        pending = last = None
        message = ""
        try:
            while True:
                snap = engine.ring_buffer.latest()
                if pending and pending.done():
                    message = str(pending.result())
                    pending = None
                if snap and snap is not last:
                    last = snap
                    if interactive:
                        print("\033[2J\033[H", end="")
                    print(
                        "pyxray",
                        engine.backend_label,
                        len(engine.ring_buffer),
                        "  [e] 导出  [q] 退出" if zh else "  [e] save  [q] quit",
                        message,
                    )
                    for m in snap.metrics.values():
                        cpu = f"{m.cpu_pct:.1f}%" if m.cpu_pct is not None else "—"
                        tcp = m.tcp_conns if m.tcp_conns is not None else "—"
                        resource = "Handles" if os.name == "nt" else "FD"
                        count = m.open_fds if m.open_fds is not None else "—"
                        print(
                            f"PID {m.pid}   CPU {cpu}   RSS {m.rss_mb:.1f} MiB   TCP {tcp}   {resource} {count}"
                        )
                        for th in snap.threads.values():
                            if th.pid == m.pid:
                                frame = pick_primary_frame(th.frames)
                                print(
                                    "  ",
                                    th.tid,
                                    th.name,
                                    states[str(int(th.state))][args.lang],
                                    f"{frame.filename}:{frame.line} {frame.function}" if frame else "—",
                                )
                    if snap.errors:
                        print(*snap.errors)
                if stop.is_set():
                    break
                if interactive:
                    with _keyboard() as read:
                        key = read().lower()
                    if key == "q":
                        break
                    if key == "e" and not pending and snap:
                        snaps = engine.ring_buffer.snapshot_copy()
                        if confirm(args):
                            path = args.export_dir / f"pyxray_{datetime.now():%Y%m%d_%H%M%S_%f}.html"
                            pending = pool.submit(save, snaps, path)
                if not interactive or os.name == "nt":
                    stop.wait(0.08)
        finally:
            stop.set()
            future.result()
            if pending:
                print(pending.result())
