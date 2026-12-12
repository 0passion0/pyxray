"""Parse structured py-spy dumps and legacy text fixtures."""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from pyxray.analyzer.classifier import classify_frame, classify_thread_state
from pyxray.models import StackFrame, ThreadSample

# Example py-spy dump headers:
# Process 20411: python3 -m uvicorn app.main:app --workers 2
# Python v3.11.2 (/usr/bin/python3.11)
# Thread 0x7f1a2c3b4700 (active): "MainThread"
# Thread 140231 (idle): "AnyIO worker thread"
#     fetch_legacy_erp (app/api/orders.py:87)
#     <module> (app/main.py:12)
_PROCESS_RE = re.compile(r"^Process\s+(?P<pid>\d+):\s*(?P<cmd>.*)$")
_THREAD_RE = re.compile(
    r"^Thread\s+(?P<tid>0x[0-9a-fA-F]+|\d+)\s+\((?P<status>[^)]+)\)(?::\s*\"(?P<name>[^\"]+)\")?"
)
_FRAME_RE = re.compile(r"^\s+(?P<func>.+?)\s+\((?P<file>.+):(?P<line>\d+)\)\s*$")


def _parse_tid(raw: str) -> int:
    if raw.lower().startswith("0x"):
        return int(raw, 16)
    return int(raw)


def parse_pyspy_dump(
    raw_output: str,
    default_pid: int,
    framework: str = "Python",
) -> Dict[str, ThreadSample]:
    """Parse multi-process, multi-thread py-spy dump output into ThreadSample dict."""
    threads: Dict[str, ThreadSample] = {}
    current_pid = default_pid
    current_tid: Optional[int] = None
    current_name: str = "MainThread"
    current_active: bool = True
    current_frames: List[StackFrame] = []

    def _flush() -> None:
        nonlocal current_tid, current_frames
        if current_tid is None:
            return
        is_main = current_name.lower() == "mainthread" or current_tid == current_pid
        os_state = "R" if current_active else "S"
        state = classify_thread_state(
            frames=current_frames,
            is_main=is_main,
            framework=framework,
            os_state=os_state,
        )
        sample = ThreadSample(
            pid=current_pid,
            tid=current_tid,
            name=current_name,
            is_main=is_main,
            state=state,
            frames=list(current_frames),
            active=current_active,
            os_state=os_state,
        )
        threads[sample.key] = sample
        current_tid = None
        current_frames = []

    for line in raw_output.splitlines():
        m_proc = _PROCESS_RE.match(line.strip())
        if m_proc:
            _flush()
            current_pid = int(m_proc.group("pid"))
            continue

        m_thread = _THREAD_RE.match(line.strip())
        if m_thread:
            _flush()
            current_tid = _parse_tid(m_thread.group("tid"))
            status_str = m_thread.group("status").lower()
            current_active = "active" in status_str and "idle" not in status_str
            current_name = m_thread.group("name") or (
                "MainThread" if current_tid == current_pid else f"Thread-{current_tid}"
            )
            current_frames = []
            continue

        m_frame = _FRAME_RE.match(line)
        if m_frame and current_tid is not None:
            func = m_frame.group("func").strip()
            filename = m_frame.group("file").strip()
            line_no = int(m_frame.group("line"))
            current_frames.append(classify_frame(filename, func, line_no))

    _flush()
    return threads


def parse_pyspy_json(output, pid, framework):
    import json

    from pyxray.models import ThreadState

    traces = json.loads(output)
    if not isinstance(traces, list):
        raise ValueError("Expected thread array")
    threads = {}
    for trace in traces:
        if trace.get("pid") != pid:
            continue
        tid = int(trace.get("os_thread_id") or trace["thread_id"])
        frames = [classify_frame(f["filename"], f["name"], int(f["line"])) for f in trace["frames"]]
        name = trace.get("thread_name")
        main = name == "MainThread" or tid == pid or (len(traces) == 1 and not name)
        active = bool(trace.get("active"))
        state = classify_thread_state(frames, main, framework, "R" if active else "S")
        if not frames:
            state = ThreadState.UNKNOWN
        elif not active and state == ThreadState.CPU_RUNNING:
            state = ThreadState.UNKNOWN
        sample = ThreadSample(
            pid,
            tid,
            name or ("MainThread" if main else f"Thread-{tid}"),
            main,
            state,
            frames,
            active,
            "R" if active else "S",
        )
        threads[sample.key] = sample
    return threads
