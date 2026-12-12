"""Process tree & OS metrics collector using psutil with zero-dependency Linux /proc fallback."""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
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
    created: float = 0
    argv: tuple[str, ...] = ()
    metrics_available: bool = True


@dataclass
class RawThreadInfo:
    pid: int
    tid: int
    name: str
    state: str  # 'R', 'S', 'D', 'T', 'Z'
    wchan: str
    cpu_time_sec: float


def detect_framework_and_server(
    cmdline: str, child_cmdlines: Optional[List[str]] = None
) -> Tuple[str, str]:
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

    if any(
        k in combined for k in ("fastapi", "uvicorn", "hypercorn", "starlette", "asgi", "target_fastapi")
    ):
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
    exe = (cmdline.split() or [""])[0].strip('"').replace("\\", "/").split("/")[-1]
    return any(
        re.match(
            r"^(?:pythonw?(?:[\d.]+)?|pypy\d*|gunicorn|uvicorn|celery|hypercorn|uwsgi|flask)(?:\.exe|:|\s|$)",
            x,
            re.I,
        )
        for x in (name, exe)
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

    return RawProcess(
        pid=pid,
        ppid=ppid,
        name=name,
        cmdline=cmdline,
        status=status,
        rss_mb=rss_mb,
        num_threads=num_threads,
        created=float(rest[19]),
        argv=tuple(raw_cmd.rstrip("\x00").split("\x00")),
        cpu_time_sec=cpu_time_sec,
    )


def scan_all_processes(root_pid=None) -> Dict[int, RawProcess]:
    """Scan all accessible host processes via psutil or /proc fallback."""
    procs: Dict[int, RawProcess] = {}
    if psutil is not None:
        attrs = [
            "pid",
            "ppid",
            "name",
            "cmdline",
            "status",
            "memory_info",
            "num_threads",
            "cpu_times",
            "create_time",
        ]
        if isinstance(root_pid, tuple):
            # One lightweight parent index for multiple independent workers.
            children = {}
            for row in psutil.process_iter(["ppid"]):
                children.setdefault(row.info["ppid"], []).append(row.pid)
            queue = list(root_pid)
            seen = set()
            processes = []
            for pid in queue:
                if pid in seen:
                    continue
                seen.add(pid)
                try:
                    processes.append(psutil.Process(pid))
                except psutil.Error:
                    continue
                queue.extend(children.get(pid, ()))
        elif root_pid is not None:
            try:
                root = psutil.Process(root_pid)
                processes = [root, *root.children(recursive=True)]
            except psutil.Error:
                return {}
        else:
            processes = psutil.process_iter(["name", "ppid"])
        for p in processes:
            try:
                if root_pid is None and os.name == "nt" and not is_python_cmdline("", p.info["name"] or ""):
                    # Keep native launchers in the parent index without fetching
                    # their arguments or collecting unrelated process metrics.
                    procs[p.pid] = RawProcess(
                        p.pid, p.info["ppid"] or 0, p.info["name"] or "", "", metrics_available=False
                    )
                    continue
                info = p.as_dict(
                    attrs=attrs
                    if root_pid is not None
                    else ["pid", "ppid", "name", "cmdline", "create_time"]
                )
                pid = int(info["pid"])
                cmdline_list = info.get("cmdline") or []
                cmdline = " ".join(cmdline_list).strip() or (info.get("name") or "")
                mem = info.get("memory_info")
                rss_mb = (mem.rss / (1024.0 * 1024.0)) if mem else 0.0
                ct = info.get("cpu_times")
                cpu_time = (ct.user + ct.system) if ct else 0.0
                procs[pid] = RawProcess(
                    pid=pid,
                    ppid=int(info.get("ppid") or 0),
                    name=str(info.get("name") or ""),
                    cmdline=cmdline,
                    status=str(info.get("status") or "S")[:1].upper(),
                    rss_mb=rss_mb,
                    num_threads=int(info.get("num_threads") or 1),
                    created=float(info.get("create_time") or 0),
                    argv=tuple(cmdline_list),
                    metrics_available=bool(mem and ct and info.get("num_threads") is not None),
                    cpu_time_sec=cpu_time,
                )
            except (psutil.Error, OSError, ValueError, TypeError):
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
        if depth == 0 and (
            has_children or "master" in low_cmd or "gunicorn" in low_cmd or "uvicorn" in low_cmd
        ):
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
            created=rp.created,
            argv=rp.argv,
        )
    return result


class ProcessMetricsTracker:
    """Computes live CPU% deltas and OS resource metrics per PID across sampling ticks."""

    def __init__(self) -> None:
        self._regions_at = {}
        self._prev_cpu: Dict[
            tuple[int, float], Tuple[float, float]
        ] = {}  # pid -> (cpu_time_sec, monotonic_ts)

    def collect(self, pids, all_procs):
        now = time.monotonic()
        metrics = {}
        prev, self._prev_cpu = self._prev_cpu, {}
        for pid in pids:
            rp = all_procs[pid]
            if not rp.metrics_available:
                continue
            identity = (pid, rp.created)
            sec, start = prev.get(identity, (rp.cpu_time_sec, now))
            cpu = (
                round(max(0, rp.cpu_time_sec - sec) * 100 / max(0.01, now - start), 1)
                if identity in prev
                else None
            )
            self._prev_cpu[identity] = (rp.cpu_time_sec, now)
            fds = tcp = pss = uss = shared = None
            regions = ()
            if os.name != "nt":
                # Full smaps is substantially more expensive than smaps_rollup.
                inspect = identity not in self._regions_at or now - self._regions_at[identity] >= 10
                if inspect:
                    self._regions_at[identity] = now
                detail = read_process_memory_detail(pid, include_regions=inspect)
                if detail:
                    pss, uss, shared = detail.pss_mb, detail.uss_mb, detail.shared_mb
                    regions = tuple((r.name, r.category, r.pss_mb, r.rss_mb) for r in detail.regions)
            if psutil:
                try:
                    proc = psutil.Process(pid)
                    if rp.created and proc.create_time() != rp.created:
                        continue
                except psutil.Error:
                    continue
                try:
                    fds = proc.num_handles() if os.name == "nt" else proc.num_fds()
                except (psutil.Error, OSError):
                    pass
                try:
                    tcp = len(proc.net_connections(kind="tcp"))
                except (psutil.Error, OSError):
                    pass
                if os.name == "nt":
                    try:
                        uss = round(proc.memory_full_info().uss / 1048576, 2)
                    except (psutil.Error, OSError, AttributeError):
                        pass
            else:
                try:
                    fds = len(os.listdir(f"/proc/{pid}/fd"))
                except OSError:
                    pass
            metrics[pid] = ProcessMetrics(
                pid,
                cpu,
                round(rp.rss_mb, 2),
                rp.num_threads,
                fds,
                tcp,
                rp.status,
                pss,
                uss,
                shared,
                regions,
            )
        self._regions_at = {k: t for k, t in self._regions_at.items() if k in self._prev_cpu}
        return metrics
