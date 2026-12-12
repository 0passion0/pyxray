"""Systemd service discovery using systemctl show MainPID,ControlGroup + cgroup.procs."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Set, Tuple

from pyxray.discovery.procfs import (
    RawProcess,
    build_process_tree,
    detect_framework_and_server,
    is_python_cmdline,
    scan_all_processes,
)
from pyxray.models import ProcessInfo


@dataclass
class SystemdUnitInfo:
    service_name: str
    main_pid: int
    control_group: str
    cgroup_pids: Set[int]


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


def parse_systemctl_show_output(output: str) -> Tuple[int, str]:
    """Parse `systemctl show <svc> -p MainPID,ControlGroup --value` (or key=value)."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    main_pid = 0
    cgroup = ""

    if any("=" in ln for ln in lines):
        for ln in lines:
            if ln.startswith("MainPID="):
                val = ln.split("=", 1)[1].strip()
                if val.isdigit():
                    main_pid = int(val)
            elif ln.startswith("ControlGroup="):
                cgroup = ln.split("=", 1)[1].strip()
    else:
        if len(lines) >= 1 and lines[0].isdigit():
            main_pid = int(lines[0])
        if len(lines) >= 2:
            cgroup = lines[1]
    return main_pid, cgroup


def read_cgroup_pids(control_group: str, cgroup_root: str = "/sys/fs/cgroup") -> Set[int]:
    """Read all PIDs belonging to a systemd ControlGroup (supports cgroup v2 and v1)."""
    pids: Set[int] = set()
    if not control_group:
        return pids

    rel = control_group.lstrip("/")
    candidates = [
        os.path.join(cgroup_root, rel, "cgroup.procs"),
        os.path.join(cgroup_root, "systemd", rel, "cgroup.procs"),
        os.path.join(cgroup_root, "unified", rel, "cgroup.procs"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    for line in f:
                        s = line.strip()
                        if s.isdigit():
                            pids.add(int(s))
            except OSError:
                continue
    return pids


def discover_systemd_service(
    service_name: str,
    run_cmd: Callable[[List[str]], Tuple[int, str, str]] = _default_run_cmd,
    all_procs: Optional[Dict[int, RawProcess]] = None,
    cgroup_root: str = "/sys/fs/cgroup",
) -> Tuple[SystemdUnitInfo, Dict[int, ProcessInfo]]:
    """Resolve a systemd service into its full Master -> Worker -> Subprocess tree."""
    if not service_name.endswith(".service"):
        unit = f"{service_name}.service"
    else:
        unit = service_name

    if run_cmd is _default_run_cmd and shutil.which("systemctl") is None:
        raise RuntimeError(
            f"当前环境未安装 systemd (systemctl 不可用)，无法通过 --systemd {service_name} 定位服务。"
            "请改用 --pid <PID> 或 --match <关键字>。"
        )

    rc, stdout, stderr = run_cmd(["systemctl", "show", "-p", "MainPID,ControlGroup", "--", unit])
    if rc != 0:
        raise RuntimeError(f"调用 systemctl 查询服务 {unit} 失败: exit {rc}")

    main_pid, cgroup = parse_systemctl_show_output(stdout)
    cgroup_pids = read_cgroup_pids(cgroup, cgroup_root=cgroup_root)

    if main_pid <= 0 and not cgroup_pids:
        raise RuntimeError(f"systemd 服务 {unit} 当前未运行（MainPID=0 且 cgroup 无活跃进程）。")

    roots = [main_pid] if main_pid > 0 else sorted(cgroup_pids)[:1]
    tree = build_process_tree(roots, all_procs=all_procs, extra_pids=cgroup_pids)

    if not tree:
        raise RuntimeError(f"无法在进程表中找到 {unit} 的进程 (MainPID={main_pid})。")

    return SystemdUnitInfo(unit, main_pid, cgroup, cgroup_pids), tree


def list_systemd_python_services(
    run_cmd: Callable[[List[str]], Tuple[int, str, str]] = _default_run_cmd,
    all_procs: Optional[Dict[int, RawProcess]] = None,
) -> List[Dict[str, object]]:
    """Scan active systemd services running Python applications."""
    if run_cmd is _default_run_cmd and shutil.which("systemctl") is None:
        return []

    rc, stdout, _ = run_cmd(
        ["systemctl", "list-units", "--type=service", "--state=running", "--no-legend", "--no-pager"]
    )
    if rc != 0 or not stdout.strip():
        return []

    procs = all_procs if all_procs is not None else scan_all_processes()
    discovered: List[Dict[str, object]] = []

    # Fetch named properties in bounded batches instead of spawning systemctl for every unit.
    units = [
        parts[0]
        for line in stdout.splitlines()
        if (parts := line.split()) and parts[0].endswith(".service")
    ]
    records = []
    for offset in range(0, len(units), 128):
        code, properties, _ = run_cmd(
            ["systemctl", "show", "-p", "Id,MainPID,ControlGroup", "--", *units[offset : offset + 128]]
        )
        if code and not properties:
            continue
        records.extend(properties.strip().split("\n\n"))
    for record in records:
        unit = next((line[3:] for line in record.splitlines() if line.startswith("Id=")), "")
        if not unit:
            continue
        main_pid, cgroup = parse_systemctl_show_output(record)
        if main_pid <= 0 or main_pid not in procs:
            continue
        rp = procs[main_pid]
        if not is_python_cmdline(rp.cmdline, rp.name):
            continue
        cgroup_pids = read_cgroup_pids(cgroup)
        tree = build_process_tree([main_pid], all_procs=procs, extra_pids=cgroup_pids)
        fw, server = detect_framework_and_server(rp.cmdline, [p.cmdline for p in tree.values()])
        discovered.append(
            {
                "source": "systemd",
                "service_name": unit,
                "main_pid": main_pid,
                "child_count": max(0, len(tree) - 1),
                "total_processes": len(tree),
                "framework": fw,
                "server_type": server,
                "cmdline": rp.cmdline,
                "pids": sorted(tree.keys()),
            }
        )
    return discovered
