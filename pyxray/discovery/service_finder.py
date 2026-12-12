"""Unified service discovery (`pyxray list`) and target resolver."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from pyxray.discovery.procfs import (
    RawProcess,
    build_process_tree,
    detect_framework_and_server,
    is_python_cmdline,
    scan_all_processes,
)
from pyxray.discovery.supervisor import (
    discover_supervisor_program,
    list_supervisor_python_services,
)
from pyxray.discovery.systemd import (
    discover_systemd_service,
    list_systemd_python_services,
)
from pyxray.models import ProcessInfo


@dataclass
class DiscoveredService:
    source: str  # "systemd" | "supervisor" | "standalone"
    service_name: str
    main_pid: int
    child_count: int
    total_processes: int
    framework: str
    server_type: str
    cmdline: str
    pids: List[int] = field(default_factory=list)
    created: float = 0

    def to_dict(self) -> Dict[str, object]:
        return {
            "source": self.source,
            "created": self.created,
            "serviceName": self.service_name,
            "mainPid": self.main_pid,
            "childCount": self.child_count,
            "totalProcesses": self.total_processes,
            "framework": self.framework,
            "serverType": self.server_type,
            "cmdline": self.cmdline,
            "pids": self.pids,
        }


@dataclass
class TargetResolution:
    service_name: str
    discovery_mode: str  # "systemd" | "supervisor" | "pid" | "match"
    main_pid: int
    framework: str
    server_type: str
    processes: Dict[int, ProcessInfo]


def _derive_standalone_name(cmdline: str, pid: int) -> str:
    tokens = cmdline.split()[1:]
    for tok in tokens:
        if tok.endswith(".py"):
            return os.path.basename(tok)
        if ":" in tok and all(part.replace(".", "").isidentifier() for part in tok.split(":")):
            return tok
    if len(tokens) >= 2 and tokens[0] == "-m":
        return tokens[1]
    return f"python-{pid}"


def discover_all_services(
    include_self: bool = False,
    all_procs: Optional[Dict[int, RawProcess]] = None,
) -> List[DiscoveredService]:
    """Aggregate Python services across systemd, supervisor, and standalone process trees."""
    procs = all_procs if all_procs is not None else scan_all_processes()
    my_pid = os.getpid()

    # A Python launcher may own both this sampler and unrelated application
    # processes. Exclude our ancestors before grouping the remaining roots.
    ancestors = set()
    if not include_self:
        pid = my_pid
        while pid in procs and pid not in ancestors:
            ancestors.add(pid)
            pid = procs[pid].ppid

    results: List[DiscoveredService] = []
    claimed_pids: Set[int] = set()

    if os.name == "nt":
        from .procfs import psutil

        if psutil:
            for service in psutil.win_service_iter():
                try:
                    pid = service.pid()
                    if pid not in procs or pid in ancestors:
                        continue
                    rp = procs[pid]
                    if not is_python_cmdline(rp.cmdline, rp.name):
                        continue
                    tree = build_process_tree([pid], all_procs=procs)
                    fw, srv = detect_framework_and_server(rp.cmdline)
                    results.append(
                        DiscoveredService(
                            "windows",
                            service.name(),
                            pid,
                            len(tree) - 1,
                            len(tree),
                            fw,
                            srv,
                            rp.cmdline,
                            sorted(tree),
                        )
                    )
                    claimed_pids.update(tree)
                except (psutil.Error, OSError):
                    continue
    # 1. Systemd Python services
    for item in list_systemd_python_services(all_procs=procs) if os.name != "nt" else ():
        pids = list(item["pids"])  # type: ignore[arg-type]
        if not include_self and my_pid in pids:
            continue
        claimed_pids.update(pids)
        results.append(
            DiscoveredService(
                source="systemd",
                service_name=str(item["service_name"]),
                main_pid=int(item["main_pid"]),  # type: ignore[arg-type]
                child_count=int(item["child_count"]),  # type: ignore[arg-type]
                total_processes=int(item["total_processes"]),  # type: ignore[arg-type]
                framework=str(item["framework"]),
                server_type=str(item["server_type"]),
                cmdline=str(item["cmdline"]),
                pids=pids,
            )
        )

    # 2. Supervisor Python services
    for item in list_supervisor_python_services(all_procs=procs) if os.name != "nt" else ():
        pids = list(item["pids"])  # type: ignore[arg-type]
        if not include_self and my_pid in pids:
            continue
        if any(p in claimed_pids for p in pids):
            continue
        claimed_pids.update(pids)
        results.append(
            DiscoveredService(
                source="supervisor",
                service_name=str(item["service_name"]),
                main_pid=int(item["main_pid"]),  # type: ignore[arg-type]
                child_count=int(item["child_count"]),  # type: ignore[arg-type]
                total_processes=int(item["total_processes"]),  # type: ignore[arg-type]
                framework=str(item["framework"]),
                server_type=str(item["server_type"]),
                cmdline=str(item["cmdline"]),
                pids=pids,
            )
        )

    # 3. Standalone Python root processes (whose parent is NOT another Python process)
    python_pids = {
        pid
        for pid, rp in procs.items()
        if is_python_cmdline(rp.cmdline, rp.name)
        and pid not in claimed_pids
        and pid not in ancestors
        and " -m pyxray " not in rp.cmdline
        and "pyxray.exe " not in rp.cmdline
    }

    root_candidates = [pid for pid in sorted(python_pids) if procs[pid].ppid not in python_pids]

    for root_pid in root_candidates:
        if root_pid in claimed_pids:
            continue
        tree = build_process_tree([root_pid], all_procs=procs)
        pids = sorted(tree.keys())
        if not include_self and my_pid in pids:
            continue
        claimed_pids.update(pids)
        rp = procs[root_pid]
        fw, server = detect_framework_and_server(rp.cmdline, [p.cmdline for p in tree.values()])
        results.append(
            DiscoveredService(
                source="standalone",
                service_name=_derive_standalone_name(rp.cmdline, root_pid),
                main_pid=root_pid,
                child_count=max(0, len(tree) - 1),
                total_processes=len(tree),
                framework=fw,
                server_type=server,
                cmdline=rp.cmdline,
                pids=pids,
            )
        )

    for service in results:
        if service.main_pid in procs:
            service.created = procs[service.main_pid].created
    return results


def resolve_target(
    systemd: Optional[str] = None,
    supervisor: Optional[str] = None,
    pid: Optional[int] = None,
    match: Optional[str] = None,
    all_procs: Optional[Dict[int, RawProcess]] = None,
) -> TargetResolution:
    """Resolve CLI target arguments into a unified Master -> Worker -> Subprocess tree."""
    procs = all_procs if all_procs is not None else scan_all_processes(pid)

    if os.name == "nt" and (systemd or supervisor):
        raise RuntimeError("systemd / Supervisor require Linux. Use --pid or --match.")
    if systemd:
        unit, tree = discover_systemd_service(systemd, all_procs=procs)
        main_pid = unit.main_pid if unit.main_pid in tree else sorted(tree.keys())[0]
        fw, srv = detect_framework_and_server(tree[main_pid].cmdline, [p.cmdline for p in tree.values()])
        return TargetResolution(
            service_name=unit.service_name,
            discovery_mode="systemd",
            main_pid=main_pid,
            framework=fw,
            server_type=srv,
            processes=tree,
        )

    if supervisor:
        entries, tree = discover_supervisor_program(supervisor, all_procs=procs)
        main_pid = entries[0].pid if entries and entries[0].pid in tree else sorted(tree.keys())[0]
        fw, srv = detect_framework_and_server(tree[main_pid].cmdline, [p.cmdline for p in tree.values()])
        return TargetResolution(
            service_name=supervisor,
            discovery_mode="supervisor",
            main_pid=main_pid,
            framework=fw,
            server_type=srv,
            processes=tree,
        )

    if pid is not None:
        if pid not in procs:
            raise RuntimeError(
                f"PID {pid} unavailable. Check permissions or process status. / 未找到进程，请检查权限及运行状态。"
            )
        tree = build_process_tree([pid], all_procs=procs)
        fw, srv = detect_framework_and_server(tree[pid].cmdline, [p.cmdline for p in tree.values()])
        return TargetResolution(
            service_name=_derive_standalone_name(tree[pid].cmdline, pid),
            discovery_mode="pid",
            main_pid=pid,
            framework=fw,
            server_type=srv,
            processes=tree,
        )

    if match:
        low = match.lower()
        my_pid = os.getpid()
        matched_pids = [
            p
            for p, rp in sorted(procs.items())
            if p != my_pid
            and is_python_cmdline(rp.cmdline, rp.name)
            and " -m pyxray " not in rp.cmdline
            and "pyxray.exe " not in rp.cmdline
            and (low in rp.cmdline.lower() or low in rp.name.lower())
        ]
        if not matched_pids:
            raise RuntimeError("No matching Python process / 没有匹配的 Python 进程")
        matched_set = set(matched_pids)
        roots = [p for p in matched_pids if procs[p].ppid not in matched_set] or [matched_pids[0]]
        tree = build_process_tree(roots, all_procs=procs)
        main_pid = roots[0]
        fw, srv = detect_framework_and_server(tree[main_pid].cmdline, [p.cmdline for p in tree.values()])
        return TargetResolution(
            service_name=match,
            discovery_mode="match",
            main_pid=main_pid,
            framework=fw,
            server_type=srv,
            processes=tree,
        )

    raise ValueError("必须指定 --systemd、--supervisor、--pid 或 --match 之一。")
