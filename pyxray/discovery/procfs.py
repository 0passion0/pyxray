"""Process tree & OS metrics collector using psutil with zero-dependency Linux /proc fallback."""

from __future__ import annotations

from dataclasses import dataclass
import os
import time
from typing import Dict, List, Optional, Set, Tuple

from pyxray.discovery.memory import read_process_memory_detail
from pyxray.models import ProcessInfo, ProcessMetrics

try:
    import psutil  # type: ignore
except ImportError:
    psutil = None

CLK_TCK = os.sysconf(os.sysconf_names["SC_CLK_TCK"]) if hasattr(os, "sysconf") else 100
PAGE_SIZE = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096


@dataclass
class RawProcess:
    pid: int
    ppid: int
    name: str
    cmdline: str
    status: str = "S"
    rss_mb: float = 0.0
    num_threads: int = 1
    open_fds: int = 0
    tcp_conns: int = 0
    cpu_time_sec: float = 0.0


@dataclass
class RawThreadInfo:
    pid: int
    tid: int
    name: str
    state: str  # 'R', 'S', 'D', 'T', 'Z'
    wchan: str
    cpu_time_sec: float


def detect_framework_and_server(cmdline: str, child_cmdlines: Optional[List[str]] = None) -> Tuple[str, str]:
    """Identify Python web framework and WSGI/ASGI server from command lines."""
    combined = " ".join([cmdline] + (child_cmdlines or [])).lower()

    server = "python"
    if "uvicorn" in combined:
        server = "uvicorn"
    elif "gunicorn" in combined:
        server = "gunicorn"
    elif "hypercorn" in combined:
        server = "hypercorn"
    elif "uwsgi" in combined:
        server = "uwsgi"
    elif "celery" in combined:
        server = "celery"

    if any(k in combined for k in ("fastapi", "uvicorn", "hypercorn", "starlette", "asgi", "target_fastapi")):
        return "FastAPI / ASGI", server if server != "python" else "uvicorn"
    if any(k in combined for k in ("django", "manage.py", "wsgi", "gunicorn", "uwsgi", "target_django")):
        return "Django / WSGI", server if server != "python" else "gunicorn"
    if "celery" in combined:
        return "Celery Worker", "celery"
    if "flask" in combined:
        return "Flask / WSGI", server
    if "aiohttp" in combined:
        return "aiohttp / ASGI", server
    return "Python", server


def is_python_cmdline(cmdline: str, name: str = "") -> bool:
    low = f"{name} {cmdline}".lower()
    return any(
        tok in low
        for tok in (
            "python",
            "gunicorn",
            "uvicorn",
            "celery",
            "hypercorn",
            "uwsgi",
            "django",
            "fastapi",
            "flask",
        )
    )


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _read_proc_raw(pid: int) -> Optional[RawProcess]:
    stat_txt = _read_text(f"/proc/{pid}/stat")
    if not stat_txt:
        return None
    rparen = stat_txt.rfind(")")
    lparen = stat_txt.find("(")
    if lparen == -1 or rparen == -1:
        return None
    name = stat_txt[lparen + 1 : rparen]
    rest = stat_txt[rparen + 2 :].split()
    if len(rest) < 22:
        return None

    status = rest[0]
    ppid = int(rest[1])
    utime = int(rest[11])
    stime = int(rest[12])
    num_threads = int(rest[17])
    rss_pages = int(rest[21])
    rss_mb = (rss_pages * PAGE_SIZE) / (1024.0 * 1024.0)
    cpu_time_sec = (utime + stime) / float(CLK_TCK)

    raw_cmd = _read_text(f"/proc/{pid}/cmdline")
    cmdline = " ".join(part for part in raw_cmd.split("\x00") if part).strip() or name

    open_fds = 0
    tcp_conns = 0
    fd_dir = f"/proc/{pid}/fd"
    try:
        entries = os.listdir(fd_dir)
        open_fds = len(entries)
        for fd in entries:
            try:
                target = os.readlink(os.path.join(fd_dir, fd))
                if target.startswith("socket:"):
                    tcp_conns += 1
            except OSError:
                continue
    except OSError:
        pass

    return RawProcess(
        pid=pid,
        ppid=ppid,
        name=name,
        cmdline=cmdline,
        status=status,
        rss_mb=rss_mb,
        num_threads=num_threads,
        open_fds=open_fds,
        tcp_conns=tcp_conns,
        cpu_time_sec=cpu_time_sec,
    )


def scan_all_processes() -> Dict[int, RawProcess]:
    """Scan all accessible host processes via psutil or /proc fallback."""
    procs: Dict[int, RawProcess] = {}
    if psutil is not None:
        for p in psutil.process_iter(
            ["pid", "ppid", "name", "cmdline", "status", "memory_info", "num_threads", "cpu_times"]
        ):
            try:
                info = p.info
                pid = int(info["pid"])
                cmdline_list = info.get("cmdline") or []
                cmdline = " ".join(cmdline_list).strip() or (info.get("name") or "")
                mem = info.get("memory_info")
                rss_mb = (mem.rss / (1024.0 * 1024.0)) if mem else 0.0
                ct = info.get("cpu_times")
                cpu_time = (ct.user + ct.system) if ct else 0.0
                open_fds = 0
                tcp_conns = 0
                try:
                    open_fds = p.num_fds()
                except Exception:
                    pass
                try:
                    tcp_conns = len(p.net_connections(kind="inet"))
                except Exception:
                    pass
                procs[pid] = RawProcess(
                    pid=pid,
                    ppid=int(info.get("ppid") or 0),
                    name=str(info.get("name") or ""),
                    cmdline=cmdline,
                    status=str(info.get("status") or "S")[:1].upper(),
                    rss_mb=rss_mb,
                    num_threads=int(info.get("num_threads") or 1),
                    open_fds=open_fds,
                    tcp_conns=tcp_conns,
                    cpu_time_sec=cpu_time,
                )
            except Exception:
                continue
        return procs

    # Pure Linux /proc fallback
    try:
        entries = os.listdir("/proc")
    except OSError:
        return procs

    for entry in entries:
        if not entry.isdigit():
            continue
        raw = _read_proc_raw(int(entry))
        if raw is not None:
            procs[raw.pid] = raw
    return procs


def read_process_threads(pid: int) -> List[RawThreadInfo]:
    """Read live OS thread list, names, states, and kernel wait channels for a PID."""
    threads: List[RawThreadInfo] = []
    task_dir = f"/proc/{pid}/task"
    try:
        tids = [int(t) for t in os.listdir(task_dir) if t.isdigit()]
    except OSError:
        return threads

    for tid in sorted(tids):
        stat_txt = _read_text(f"{task_dir}/{tid}/stat")
        if not stat_txt:
            continue
        rparen = stat_txt.rfind(")")
        lparen = stat_txt.find("(")
        if lparen == -1 or rparen == -1:
            continue
        comm = _read_text(f"{task_dir}/{tid}/comm").strip() or stat_txt[lparen + 1 : rparen]
        rest = stat_txt[rparen + 2 :].split()
        if len(rest) < 13:
            continue
        state = rest[0]
        utime = int(rest[11])
        stime = int(rest[12])
        wchan = _read_text(f"{task_dir}/{tid}/wchan").strip()
        threads.append(
            RawThreadInfo(
                pid=pid,
                tid=tid,
                name="MainThread" if tid == pid else comm,
                state=state,
                wchan=wchan,
                cpu_time_sec=(utime + stime) / float(CLK_TCK),
            )
        )
    return threads


def build_process_tree(
    root_pids: List[int],
    all_procs: Optional[Dict[int, RawProcess]] = None,
    extra_pids: Optional[Set[int]] = None,
) -> Dict[int, ProcessInfo]:
    """Recursively collect Master -> Worker -> Subprocess tree starting from root_pids."""
    if all_procs is None:
        all_procs = scan_all_processes()

    children_map: Dict[int, List[int]] = {}
    for pid, rp in all_procs.items():
        children_map.setdefault(rp.ppid, []).append(pid)

    visited: List[int] = []
    seen: Set[int] = set()
    queue: List[Tuple[int, int]] = []  # (pid, depth)

    for rp_pid in root_pids:
        if rp_pid in all_procs and rp_pid not in seen:
            seen.add(rp_pid)
            queue.append((rp_pid, 0))

    if extra_pids:
        for ep in sorted(extra_pids):
            if ep in all_procs and ep not in seen:
                # Determine depth relative to roots
                parent = all_procs[ep].ppid
                depth = 1 if parent in seen else 0
                seen.add(ep)
                queue.append((ep, depth))

    depths: Dict[int, int] = {}
    idx = 0
    while idx < len(queue):
        curr, depth = queue[idx]
        idx += 1
        visited.append(curr)
        depths[curr] = depth
        for child in sorted(children_map.get(curr, [])):
            if child not in seen:
                seen.add(child)
                queue.append((child, depth + 1))

    cmdlines = [all_procs[p].cmdline for p in visited if p in all_procs]
    root_cmd = all_procs[visited[0]].cmdline if visited and visited[0] in all_procs else ""
    framework, _ = detect_framework_and_server(root_cmd, cmdlines)

    result: Dict[int, ProcessInfo] = {}
    worker_counter = 0
    has_children = any(d > 0 for d in depths.values())
    for pid in visited:
        rp = all_procs[pid]
        depth = depths.get(pid, 0)
        low_cmd = rp.cmdline.lower()
        if depth == 0 and (has_children or "master" in low_cmd or "gunicorn" in low_cmd or "uvicorn" in low_cmd):
            role = "Master"
            w_idx = None
        elif depth == 1 or "worker" in low_cmd:
            role = "Worker"
            worker_counter += 1
            w_idx = worker_counter
        elif depth == 0:
            role = "Master"
            w_idx = None
        else:
            role = "Subprocess"
            w_idx = None

        result[pid] = ProcessInfo(
            pid=pid,
            ppid=rp.ppid,
            role=role,
            name=rp.name,
            cmdline=rp.cmdline,
            framework=framework,
            worker_index=w_idx,
        )
    return result


class ProcessMetricsTracker:
    """Computes live CPU% deltas and OS resource metrics per PID across sampling ticks."""

    def __init__(self) -> None:
        self._prev_cpu: Dict[int, Tuple[float, float]] = {}  # pid -> (cpu_time_sec, monotonic_ts)

    def collect(self, pids: List[int]) -> Dict[int, ProcessMetrics]:
        now = time.monotonic()
        all_procs = scan_all_processes()
        metrics: Dict[int, ProcessMetrics] = {}

        for pid in pids:
            rp = all_procs.get(pid)
            if rp is None:
                continue
            cpu_pct = 0.0
            prev = self._prev_cpu.get(pid)
            if prev is not None:
                dt = max(0.05, now - prev[1])
                dc = max(0.0, rp.cpu_time_sec - prev[0])
                cpu_pct = min(100.0 * max(1, os.cpu_count() or 1), (dc / dt) * 100.0)
            self._prev_cpu[pid] = (rp.cpu_time_sec, now)

            mem_detail = read_process_memory_detail(pid, include_regions=False)
            pss_mb = mem_detail.pss_mb if mem_detail and mem_detail.pss_mb > 0 else rp.rss_mb
            uss_mb = mem_detail.uss_mb if mem_detail and mem_detail.uss_mb > 0 else rp.rss_mb
            shared_mb = mem_detail.shared_mb if mem_detail else 0.0

            metrics[pid] = ProcessMetrics(
                pid=pid,
                cpu_pct=round(cpu_pct, 1),
                rss_mb=round(rp.rss_mb, 1),
                num_threads=rp.num_threads,
                open_fds=rp.open_fds,
                tcp_conns=rp.tcp_conns,
                status=rp.status,
                pss_mb=round(pss_mb, 1),
                uss_mb=round(uss_mb, 1),
                shared_mb=round(shared_mb, 1),
            )
        return metrics
