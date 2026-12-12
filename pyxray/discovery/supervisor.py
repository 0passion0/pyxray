"""Supervisor service discovery supporting single programs and process groups (e.g. myapi:*)."""

from __future__ import annotations

import fnmatch
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from pyxray.discovery.procfs import (
    RawProcess,
    build_process_tree,
    detect_framework_and_server,
    is_python_cmdline,
    scan_all_processes,
)
from pyxray.models import ProcessInfo


@dataclass
class SupervisorEntry:
    name: str
    state: str
    pid: Optional[int]
    group: Optional[str] = None


_STATUS_RE = re.compile(
    r"^(?P<name>\S+)\s+(?P<state>RUNNING|STARTING|STOPPED|BACKOFF|FATAL|EXITED)\s*(?:pid\s+(?P<pid>\d+))?",
    re.IGNORECASE,
)


def _default_run_cmd(args: List[str]) -> Tuple[int, str, str]:
    try:
        res = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return res.returncode, res.stdout, res.stderr
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return 127, "", "Service manager unavailable"


def parse_supervisorctl_status(output: str) -> List[SupervisorEntry]:
    """Parse `supervisorctl status` stdout into structured entries."""
    entries: List[SupervisorEntry] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = _STATUS_RE.match(line)
        if not m:
            continue
        name = m.group("name")
        state = m.group("state").upper()
        pid_str = m.group("pid")
        pid = int(pid_str) if pid_str and pid_str.isdigit() else None
        group = name.split(":", 1)[0] if ":" in name else None
        entries.append(SupervisorEntry(name=name, state=state, pid=pid, group=group))
    return entries


def match_supervisor_entries(entries: List[SupervisorEntry], target: str) -> List[SupervisorEntry]:
    """Match a single supervisor program name or wildcard group like `myapi:*` or `myapi`."""
    matched: List[SupervisorEntry] = []
    clean = target.strip()
    is_group_wildcard = clean.endswith(":*")
    group_prefix = clean[:-2] if is_group_wildcard else clean

    for entry in entries:
        if entry.state != "RUNNING" or not entry.pid:
            continue
        if entry.name == clean:
            matched.append(entry)
        elif is_group_wildcard and entry.group == group_prefix:
            matched.append(entry)
        elif "*" in clean and fnmatch.fnmatch(entry.name, clean):
            matched.append(entry)
        elif ":" not in clean and entry.group == clean:
            matched.append(entry)
    return matched


def discover_supervisor_program(
    program_name: str,
    run_cmd: Callable[[List[str]], Tuple[int, str, str]] = _default_run_cmd,
    all_procs: Optional[Dict[int, RawProcess]] = None,
) -> Tuple[List[SupervisorEntry], Dict[int, ProcessInfo]]:
    """Resolve a supervisor program or process group into its full process tree."""
    if run_cmd is _default_run_cmd and shutil.which("supervisorctl") is None:
        raise RuntimeError(
            f"当前环境未安装 Supervisor (supervisorctl 不可用)，无法定位 {program_name}。"
            "请改用 --pid <PID> 或 --match <关键字>。"
        )

    rc, stdout, stderr = run_cmd(["supervisorctl", "status"])
    if rc != 0 and not stdout.strip():
        raise RuntimeError(f"调用 supervisorctl status 失败: exit {rc}")

    entries = parse_supervisorctl_status(stdout)
    matched = match_supervisor_entries(entries, program_name)

    if not matched:
        # Fallback to `supervisorctl pid <program_name>`
        rc_pid, out_pid, _ = run_cmd(["supervisorctl", "pid", program_name])
        if rc_pid == 0 and out_pid.strip().isdigit() and int(out_pid.strip()) > 0:
            pid_val = int(out_pid.strip())
            matched = [SupervisorEntry(name=program_name, state="RUNNING", pid=pid_val)]

    if not matched:
        raise RuntimeError(f"在 supervisorctl 中未找到正在运行的程序或进程组: {program_name}")

    root_pids = [e.pid for e in matched if e.pid is not None]
    tree = build_process_tree(root_pids, all_procs=all_procs)
    if not tree:
        raise RuntimeError(f"无法读取 Supervisor 程序 {program_name} 的进程信息 (PIDs={root_pids})。")

    return matched, tree


def list_supervisor_python_services(
    run_cmd: Callable[[List[str]], Tuple[int, str, str]] = _default_run_cmd,
    all_procs: Optional[Dict[int, RawProcess]] = None,
) -> List[Dict[str, object]]:
    """List Python programs/groups managed by Supervisor."""
    if run_cmd is _default_run_cmd and shutil.which("supervisorctl") is None:
        return []

    rc, stdout, _ = run_cmd(["supervisorctl", "status"])
    if rc != 0 and not stdout.strip():
        return []

    procs = all_procs if all_procs is not None else scan_all_processes()
    entries = parse_supervisorctl_status(stdout)

    # Group by supervisor group name if present
    grouped: Dict[str, List[SupervisorEntry]] = {}
    for e in entries:
        if e.state != "RUNNING" or not e.pid or e.pid not in procs:
            continue
        rp = procs[e.pid]
        if not is_python_cmdline(rp.cmdline, rp.name):
            continue
        key = f"{e.group}:*" if e.group else e.name
        grouped.setdefault(key, []).append(e)

    results: List[Dict[str, object]] = []
    for svc_name, items in grouped.items():
        pids = [i.pid for i in items if i.pid is not None]
        tree = build_process_tree(pids, all_procs=procs)
        main_pid = pids[0]
        rp = procs[main_pid]
        fw, server = detect_framework_and_server(rp.cmdline, [p.cmdline for p in tree.values()])
        results.append(
            {
                "source": "supervisor",
                "service_name": svc_name,
                "main_pid": main_pid,
                "child_count": max(0, len(tree) - 1),
                "total_processes": len(tree),
                "framework": fw,
                "server_type": server,
                "cmdline": rp.cmdline,
                "pids": sorted(tree.keys()),
            }
        )
    return results
