"""Real-time hierarchical terminal dashboard (`rich` primary + ANSI stdlib fallback)."""

from __future__ import annotations

from datetime import datetime
import select
import sys
import termios
import threading
import time
import tty
from typing import Optional

from pyxray.analyzer.classifier import pick_primary_frame
from pyxray.models import THREAD_STATE_LABELS, Snapshot, ThreadState
from pyxray.report.generator import generate_html_report
from pyxray.sampler.engine import SamplingEngine

try:
    from rich.console import Console  # type: ignore
    from rich.live import Live  # type: ignore
    from rich.panel import Panel  # type: ignore
    from rich.tree import Tree  # type: ignore
except ImportError:
    Console = None  # type: ignore
    Live = None  # type: ignore


def _format_plain_snapshot(
    engine: SamplingEngine,
    snap: Snapshot,
    status_msg: str,
) -> str:
    lines = [
        f"pyxray watch | 服务: {engine.target.service_name} ({engine.target.framework}) | 窗口: {engine.ring_buffer.window_sec:.0f}s | 缓冲快照: {len(engine.ring_buffer)}",
        f"采样器: {engine.backend_label} | 快捷键: [e] 一键导出最近 {engine.ring_buffer.window_sec:.0f}s HTML 报告  [q] 退出",
        "-" * 96,
    ]
    for pid, proc in sorted(snap.processes.items()):
        m = snap.metrics.get(pid)
        m_txt = (
            f"CPU {m.cpu_pct:5.1f}% | RSS {m.rss_mb:6.1f} MB | Thr {m.num_threads} | FD {m.open_fds} | TCP {m.tcp_conns}"
            if m
            else ""
        )
        lines.append(f"[{proc.role}] PID {pid} ({proc.name})  {m_txt}")
        p_threads = [t for t in snap.threads.values() if t.pid == pid]
        for th in sorted(p_threads, key=lambda x: (0 if x.is_main else 1, x.tid)):
            st_lbl = THREAD_STATE_LABELS.get(int(th.state), "未知")
            primary = pick_primary_frame(th.frames)
            top = f"{primary.function} ({primary.filename}:{primary.line})" if primary else "<idle>"
            lines.append(f"  ├─ {th.name} (TID {th.tid}) [{st_lbl}] -> {top}")
    if status_msg:
        lines.append("-" * 96)
        lines.append(status_msg)
    return "\n".join(lines)


def _render_rich_tree(engine: SamplingEngine, snap: Snapshot, status_msg: str):
    tree = Tree(
        f"[bold cyan]{engine.target.service_name}[/bold cyan] "
        f"([dim]{engine.target.framework} · 缓冲 {len(engine.ring_buffer)} 帧[/dim])"
    )
    for pid, proc in sorted(snap.processes.items()):
        m = snap.metrics.get(pid)
        m_txt = (
            f"CPU {m.cpu_pct:.1f}% · RSS {m.rss_mb:.1f}MB · Thr {m.num_threads} · FD {m.open_fds}"
            if m
            else ""
        )
        p_node = tree.add(f"[bold][{proc.role}] PID {pid}[/bold] {proc.name}  [dim]{m_txt}[/dim]")
        for th in sorted(
            [t for t in snap.threads.values() if t.pid == pid],
            key=lambda x: (0 if x.is_main else 1, x.tid),
        ):
            color = (
                "red"
                if th.state in (ThreadState.LOCK_WAIT, ThreadState.SUSPECTED_STUCK, ThreadState.EVENT_LOOP_BLOCKED)
                else "yellow"
                if th.state == ThreadState.IO_WAIT
                else "green"
                if th.state == ThreadState.CPU_RUNNING
                else "dim"
            )
            st_lbl = THREAD_STATE_LABELS.get(int(th.state), "未知")
            primary = pick_primary_frame(th.frames)
            top = f"{primary.function} ({primary.filename}:{primary.line})" if primary else "<idle>"
            p_node.add(f"[{color}]{th.name}[/{color}] [{color}][{st_lbl}][/{color}] -> {top}")

    subtitle = status_msg or f"[e] 一键导出最近 {engine.ring_buffer.window_sec:.0f}s HTML 报告  |  [q] 退出"
    return Panel(tree, title="pyxray 实时层级观测", subtitle=subtitle, border_style="cyan")


def run_watch_tui(
    engine: SamplingEngine,
    export_dir: str = ".",
    max_ticks: Optional[int] = None,
) -> None:
    """
    Run continuous non-blocking watch mode.
    Pressing `e` triggers background snapshot export without stalling the sampler thread.
    """
    stop_event = threading.Event()
    status_lock = threading.Lock()
    status_state = {"msg": ""}

    def _set_status(msg: str) -> None:
        with status_lock:
            status_state["msg"] = msg

    def _get_status() -> str:
        with status_lock:
            return status_state["msg"]

    def _export_async() -> None:
        snaps = engine.ring_buffer.snapshot_copy()
        if not snaps:
            _set_status("缓冲区尚无快照，请稍后再导出。")
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in engine.target.service_name)
        out_path = f"{export_dir.rstrip('/')}/pyxray_{safe_name}_{stamp}.html"
        _set_status(f"正在后台导出 {len(snaps)} 帧快照至 {out_path} ...")

        def _worker() -> None:
            try:
                generate_html_report(
                    snapshots=snaps,
                    output_path=out_path,
                    service_name=engine.target.service_name,
                    discovery_mode=engine.target.discovery_mode,
                    framework=engine.target.framework,
                    server_type=engine.target.server_type,
                    sample_interval_ms=engine.interval_ms,
                    sampler_backend=engine.backend_label,
                )
                _set_status(f"导出完成（未中断采样）：{out_path}")
            except Exception as exc:
                _set_status(f"导出失败: {exc}")

        threading.Thread(target=_worker, daemon=True).start()

    def _sampler_loop() -> None:
        ticks = 0
        interval_s = engine.interval_ms / 1000.0
        while not stop_event.is_set():
            t0 = time.monotonic()
            engine.sample_once()
            ticks += 1
            if max_ticks is not None and ticks >= max_ticks:
                stop_event.set()
                break
            rem = interval_s - (time.monotonic() - t0)
            if rem > 0:
                stop_event.wait(rem)

    sampler_thread = threading.Thread(target=_sampler_loop, daemon=True)
    sampler_thread.start()

    is_tty = sys.stdin.isatty() and sys.stdout.isatty()
    old_term = None
    if is_tty:
        try:
            old_term = termios.tcgetattr(sys.stdin.fileno())
            tty.setcbreak(sys.stdin.fileno())
        except Exception:
            old_term = None

    try:
        if Live is not None and Console is not None and is_tty:
            with Live(refresh_per_second=4) as live:
                while not stop_event.is_set():
                    snap = engine.ring_buffer.latest()
                    if snap is not None:
                        live.update(_render_rich_tree(engine, snap, _get_status()))
                    if is_tty and select.select([sys.stdin], [], [], 0.25)[0]:
                        ch = sys.stdin.read(1).lower()
                        if ch == "q":
                            stop_event.set()
                        elif ch == "e":
                            _export_async()
        else:
            while not stop_event.is_set():
                snap = engine.ring_buffer.latest()
                if snap is not None:
                    if is_tty:
                        sys.stdout.write("\033[2J\033[H")
                    sys.stdout.write(_format_plain_snapshot(engine, snap, _get_status()) + "\n")
                    sys.stdout.flush()
                if is_tty and select.select([sys.stdin], [], [], 0.35)[0]:
                    ch = sys.stdin.read(1).lower()
                    if ch == "q":
                        stop_event.set()
                    elif ch == "e":
                        _export_async()
                else:
                    time.sleep(0.35)
    except KeyboardInterrupt:
        stop_event.set()
    finally:
        stop_event.set()
        sampler_thread.join(timeout=2.0)
        if old_term is not None:
            try:
                termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, old_term)
            except Exception:
                pass
