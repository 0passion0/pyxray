"""Core data models, sliding-window RingBuffer, and interning compression."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from enum import IntEnum
import socket
import sys
import threading
import time
from typing import Any, Deque, Dict, List, Optional, Tuple


class FrameCategory(IntEnum):
    BUSINESS = 0
    FRAMEWORK = 1
    DB_IO = 2
    NET_IO = 3
    LOCK = 4
    STDLIB_THIRDPARTY = 5
    IDLE = 6


CATEGORY_LABELS: Dict[int, str] = {
    FrameCategory.BUSINESS: "Business Code",
    FrameCategory.FRAMEWORK: "Framework",
    FrameCategory.DB_IO: "Database IO",
    FrameCategory.NET_IO: "Network / Disk IO",
    FrameCategory.LOCK: "Lock / Sync Blocking",
    FrameCategory.STDLIB_THIRDPARTY: "Stdlib / 3rd-Party",
    FrameCategory.IDLE: "Idle Wait",
}


class ThreadState(IntEnum):
    CPU_RUNNING = 0
    IO_WAIT = 1
    LOCK_WAIT = 2
    IDLE = 3
    SUSPECTED_STUCK = 4
    EVENT_LOOP_BLOCKED = 5


THREAD_STATE_LABELS: Dict[int, str] = {
    ThreadState.CPU_RUNNING: "CPU Running",
    ThreadState.IO_WAIT: "IO Wait",
    ThreadState.LOCK_WAIT: "Lock Wait",
    ThreadState.IDLE: "Idle",
    ThreadState.SUSPECTED_STUCK: "Suspected Stuck",
    ThreadState.EVENT_LOOP_BLOCKED: "Event Loop Blocked",
}


@dataclass(frozen=True)
class StackFrame:
    filename: str
    function: str
    line: int
    category: FrameCategory = FrameCategory.STDLIB_THIRDPARTY
    sub_tag: str = ""
    module: str = ""


@dataclass
class ThreadSample:
    pid: int
    tid: int
    name: str
    is_main: bool
    state: ThreadState
    frames: List[StackFrame] = field(default_factory=list)
    active: bool = True
    os_state: str = "S"
    wchan: str = ""

    @property
    def key(self) -> str:
        return f"{self.pid}:{self.tid}"


@dataclass
class ProcessInfo:
    pid: int
    ppid: int
    role: str  # "Master" | "Worker" | "Subprocess"
    name: str
    cmdline: str
    framework: str = "Python"
    worker_index: Optional[int] = None


@dataclass
class ProcessMetrics:
    pid: int
    cpu_pct: float = 0.0
    rss_mb: float = 0.0
    num_threads: int = 1
    open_fds: int = 0
    tcp_conns: int = 0
    status: str = "S"
    pss_mb: float = 0.0
    uss_mb: float = 0.0
    shared_mb: float = 0.0


@dataclass
class Snapshot:
    timestamp_ms: int
    processes: Dict[int, ProcessInfo]
    metrics: Dict[int, ProcessMetrics]
    threads: Dict[str, ThreadSample]


@dataclass
class DiagnosticFinding:
    id: str
    severity: str  # "critical" | "warning" | "info"
    category: str
    title: str
    detail: str
    suggestion: str
    affected_pid: Optional[int] = None
    affected_thread: Optional[str] = None
    ratio_pct: float = 0.0
    sample_frame: str = ""
    i18n: Dict[str, Dict[str, str]] = field(default_factory=dict)


@dataclass
class HotspotItem:
    frame_id: int
    file: str
    func: str
    line: int
    category: str
    sub_tag: str
    self_samples: int
    total_samples: int
    pct: float


@dataclass
class DiagnosticReport:
    health_level: str  # "healthy" | "warning" | "critical"
    summary_headline: str
    plain_summary: str
    findings: List[DiagnosticFinding] = field(default_factory=list)
    hotspots: List[HotspotItem] = field(default_factory=list)
    i18n: Dict[str, Dict[str, str]] = field(default_factory=dict)


class SnapshotRingBuffer:
    """Thread-safe sliding window ring buffer keeping the latest N seconds of snapshots."""

    def __init__(self, window_sec: float = 60.0, max_snapshots: int = 2000) -> None:
        self.window_sec = max(1.0, float(window_sec))
        self._buffer: Deque[Snapshot] = deque(maxlen=max_snapshots)
        self._lock = threading.RLock()

    def push(self, snap: Snapshot) -> None:
        with self._lock:
            self._buffer.append(snap)
            cutoff = snap.timestamp_ms - int(self.window_sec * 1000)
            while len(self._buffer) > 1 and self._buffer[0].timestamp_ms < cutoff:
                self._buffer.popleft()

    def snapshot_copy(self) -> List[Snapshot]:
        """Return a shallow copy of current snapshots without blocking writers long."""
        with self._lock:
            return list(self._buffer)

    def latest(self) -> Optional[Snapshot]:
        with self._lock:
            return self._buffer[-1] if self._buffer else None

    def __len__(self) -> int:
        with self._lock:
            return len(self._buffer)


class CompactEncoder:
    """Deduplicates strings and stack frames into integer-indexed tables for compact HTML replay."""

    def __init__(self) -> None:
        self.strings: List[str] = []
        self._str_index: Dict[str, int] = {}
        self.frames: List[List[int]] = []
        self._frame_index: Dict[Tuple[int, int, int, int, int], int] = {}
        self.raw_frame_refs: int = 0

    def intern_str(self, value: str) -> int:
        idx = self._str_index.get(value)
        if idx is None:
            idx = len(self.strings)
            self._str_index[value] = idx
            self.strings.append(value)
        return idx

    def intern_frame(self, frame: StackFrame) -> int:
        self.raw_frame_refs += 1
        key = (
            self.intern_str(frame.filename),
            self.intern_str(frame.function),
            int(frame.line),
            int(frame.category),
            self.intern_str(frame.sub_tag),
        )
        idx = self._frame_index.get(key)
        if idx is None:
            idx = len(self.frames)
            self._frame_index[key] = idx
            self.frames.append(list(key))
        return idx


def _dominant_category(frames: List[StackFrame], state: ThreadState) -> int:
    """Pick the single semantic swimlane category for a thread at a snapshot."""
    if state == ThreadState.EVENT_LOOP_BLOCKED:
        return int(FrameCategory.LOCK)
    if state == ThreadState.SUSPECTED_STUCK:
        return int(FrameCategory.LOCK)
    if state == ThreadState.LOCK_WAIT:
        return int(FrameCategory.LOCK)
    if state == ThreadState.IDLE:
        return int(FrameCategory.IDLE)

    # Check innermost-to-outermost frames for specific bottlenecks
    for f in frames:
        if f.category == FrameCategory.LOCK:
            return int(FrameCategory.LOCK)
    for f in frames:
        if f.category in (FrameCategory.DB_IO, FrameCategory.NET_IO):
            return int(f.category)
    for f in frames:
        if f.category == FrameCategory.BUSINESS:
            return int(FrameCategory.BUSINESS)
    for f in frames:
        if f.category == FrameCategory.FRAMEWORK:
            return int(FrameCategory.FRAMEWORK)
    return int(FrameCategory.IDLE) if state == ThreadState.IDLE else int(FrameCategory.STDLIB_THIRDPARTY)


def build_compact_payload(
    snapshots: List[Snapshot],
    diagnostics: DiagnosticReport,
    service_name: str,
    discovery_mode: str,
    framework: str,
    server_type: str,
    sample_interval_ms: int,
    sampler_backend: str,
    hostname: Optional[str] = None,
    memory_profile: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Serialize snapshots + diagnostic findings + memory forensics into the interned JSON schema."""
    encoder = CompactEncoder()

    process_map: Dict[int, ProcessInfo] = {}
    thread_map: Dict[str, Dict[str, Any]] = {}

    start_ms = snapshots[0].timestamp_ms if snapshots else int(time.time() * 1000)
    end_ms = snapshots[-1].timestamp_ms if snapshots else start_ms

    encoded_snaps: List[Dict[str, Any]] = []
    for snap in snapshots:
        for pid, pinfo in snap.processes.items():
            if pid not in process_map:
                process_map[pid] = pinfo

        p_metrics: Dict[str, List[Any]] = {}
        for pid, m in snap.metrics.items():
            p_metrics[str(pid)] = [
                round(m.cpu_pct, 1),
                round(m.rss_mb, 1),
                int(m.num_threads),
                int(m.open_fds),
                int(m.tcp_conns),
                m.status,
                round(m.pss_mb if m.pss_mb > 0 else m.rss_mb, 1),
                round(m.uss_mb if m.uss_mb > 0 else m.rss_mb, 1),
            ]

        th_data: Dict[str, List[Any]] = {}
        for key, th in snap.threads.items():
            if key not in thread_map:
                thread_map[key] = {
                    "key": key,
                    "pid": th.pid,
                    "tid": th.tid,
                    "name": th.name,
                    "isMain": th.is_main,
                }
            frame_ids = [encoder.intern_frame(f) for f in th.frames]
            dom_cat = _dominant_category(th.frames, th.state)
            th_data[key] = [int(th.state), frame_ids, dom_cat]

        encoded_snaps.append(
            {
                "t": max(0, snap.timestamp_ms - start_ms),
                "ts": snap.timestamp_ms,
                "p": p_metrics,
                "th": th_data,
            }
        )

    # Sort processes: Master first, then Workers by pid
    role_order = {"Master": 0, "Worker": 1, "Subprocess": 2}
    sorted_procs = sorted(
        process_map.values(),
        key=lambda p: (role_order.get(p.role, 3), p.pid),
    )

    # Sort threads by process order, main thread first
    proc_rank = {p.pid: idx for idx, p in enumerate(sorted_procs)}
    sorted_threads = sorted(
        thread_map.values(),
        key=lambda t: (proc_rank.get(t["pid"], 999), 0 if t["isMain"] else 1, t["name"], t["tid"]),
    )

    # Encode hotspot frame IDs cleanly
    hotspots_json = [
        {
            "frameId": h.frame_id,
            "file": h.file,
            "func": h.func,
            "line": h.line,
            "category": h.category,
            "subTag": h.sub_tag,
            "selfSamples": h.self_samples,
            "totalSamples": h.total_samples,
            "pct": round(h.pct, 1),
        }
        for h in diagnostics.hotspots
    ]

    findings_json = [
        {
            "id": f.id,
            "severity": f.severity,
            "category": f.category,
            "title": f.title,
            "detail": f.detail,
            "suggestion": f.suggestion,
            "affectedPid": f.affected_pid,
            "affectedThread": f.affected_thread,
            "ratioPct": round(f.ratio_pct, 1),
            "sampleFrame": f.sample_frame,
            "i18n": f.i18n,
        }
        for f in diagnostics.findings
    ]

    raw_refs = max(1, encoder.raw_frame_refs)
    ratio = round(len(encoder.frames) / raw_refs, 4)

    return {
        "schemaVersion": "1.0",
        "meta": {
            "serviceName": service_name,
            "discoveryMode": discovery_mode,
            "framework": framework,
            "serverType": server_type,
            "hostname": hostname or socket.gethostname(),
            "pythonVersion": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "startTimeMs": start_ms,
            "endTimeMs": end_ms,
            "durationSec": round(max(0.0, (end_ms - start_ms) / 1000.0), 1),
            "sampleIntervalMs": sample_interval_ms,
            "totalSnapshots": len(encoded_snaps),
            "processCount": len(sorted_procs),
            "totalThreadCount": len(sorted_threads),
            "samplerBackend": sampler_backend,
            "compressionStats": {
                "rawFrameRefs": encoder.raw_frame_refs,
                "uniqueFrames": len(encoder.frames),
                "uniqueStrings": len(encoder.strings),
                "compressionRatio": ratio,
            },
        },
        "strings": encoder.strings,
        "frames": encoder.frames,
        "processes": [
            {
                "pid": p.pid,
                "ppid": p.ppid,
                "role": p.role,
                "name": p.name,
                "cmdline": p.cmdline,
                "framework": p.framework,
            }
            for p in sorted_procs
        ],
        "threads": sorted_threads,
        "snapshots": encoded_snaps,
        "diagnostics": {
            "healthLevel": diagnostics.health_level,
            "summaryHeadline": diagnostics.summary_headline,
            "plainSummary": diagnostics.plain_summary,
            "i18n": diagnostics.i18n,
            "findings": findings_json,
            "hotspots": hotspots_json,
        },
        "memory": memory_profile or {},
    }
