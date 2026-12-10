"""Non-intrusive Linux /proc memory forensics collector (smaps_rollup & smaps).

Reads PSS (Proportional Set Size), USS (Unique Set Size / Private), Shared CoW pages,
Anonymous heap vs. file-backed `.so` / mmap regions without ever pausing or injecting
code into the target Python service.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class MemoryRegionSummary:
    name: str
    category: str  # "python_heap" | "native_so" | "thread_stack" | "file_mmap" | "ipc_shm" | "other"
    rss_mb: float = 0.0
    pss_mb: float = 0.0
    private_dirty_mb: float = 0.0
    shared_mb: float = 0.0
    mapping_count: int = 0


@dataclass
class ProcessMemoryDetail:
    pid: int
    rss_mb: float = 0.0
    pss_mb: float = 0.0
    uss_mb: float = 0.0
    shared_mb: float = 0.0
    private_clean_mb: float = 0.0
    private_dirty_mb: float = 0.0
    anon_mb: float = 0.0
    file_backed_mb: float = 0.0
    swap_mb: float = 0.0
    vms_mb: float = 0.0
    regions: List[MemoryRegionSummary] = field(default_factory=list)


def _read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def parse_smaps_rollup_text(text: str) -> Dict[str, float]:
    """Parse `/proc/<pid>/smaps_rollup` kB fields into MB dictionary."""
    out: Dict[str, float] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, rest = line.split(":", 1)
        parts = rest.strip().split()
        if not parts:
            continue
        try:
            val_kb = float(parts[0])
        except ValueError:
            continue
        out[key.strip()] = val_kb / 1024.0
    return out


def _classify_mapping_path(path: str) -> Tuple[str, str]:
    p = path.strip()
    if not p or p == "[heap]":
        return ("Python 堆与匿名内存区 (pymalloc / heap)", "python_heap")
    if p.startswith("[stack"):
        return ("线程栈空间 ([stack])", "thread_stack")
    if p.startswith("[anon:"):
        return (f"匿名内存段 ({p})", "python_heap")
    if "/dev/shm" in p or "SYSV" in p or "memfd:" in p:
        return (f"共享内存 / IPC ({p.split('/')[-1]})", "ipc_shm")
    if ".so" in p:
        base = p.split("/")[-1]
        return (base, "native_so")
    if p.startswith("["):
        return (p, "other")
    base = p.split("/")[-1] or p
    return (base, "file_mmap")


def parse_smaps_regions(text: str) -> List[MemoryRegionSummary]:
    """Parse `/proc/<pid>/smaps` into aggregated memory regions sorted by PSS descending."""
    buckets: Dict[Tuple[str, str], MemoryRegionSummary] = {}
    current_key: Optional[Tuple[str, str]] = None

    for line in text.splitlines():
        if not line:
            continue
        # Mapping header line looks like: 7f8a123000-7f8a145000 r-xp 00000000 08:01 123 /usr/lib/libpython3.11.so
        if "-" in line and ":" not in line.split()[0]:
            parts = line.split(None, 5)
            path = parts[5].strip() if len(parts) >= 6 else ""
            # Skip deleted marker noise when naming
            clean_path = path.replace(" (deleted)", "").strip()
            name, cat = _classify_mapping_path(clean_path)
            current_key = (name, cat)
            if current_key not in buckets:
                buckets[current_key] = MemoryRegionSummary(name=name, category=cat)
            buckets[current_key].mapping_count += 1
            continue

        if current_key is None or ":" not in line:
            continue
        k, v = line.split(":", 1)
        v_parts = v.strip().split()
        if not v_parts:
            continue
        try:
            mb = float(v_parts[0]) / 1024.0
        except ValueError:
            continue
        reg = buckets[current_key]
        ks = k.strip()
        if ks == "Rss":
            reg.rss_mb += mb
        elif ks == "Pss":
            reg.pss_mb += mb
        elif ks == "Private_Dirty":
            reg.private_dirty_mb += mb
        elif ks in ("Shared_Clean", "Shared_Dirty"):
            reg.shared_mb += mb

    regions = [r for r in buckets.values() if r.rss_mb >= 0.05 or r.pss_mb >= 0.05]
    for r in regions:
        r.rss_mb = round(r.rss_mb, 2)
        r.pss_mb = round(r.pss_mb, 2)
        r.private_dirty_mb = round(r.private_dirty_mb, 2)
        r.shared_mb = round(r.shared_mb, 2)
    regions.sort(key=lambda r: (r.pss_mb, r.rss_mb), reverse=True)
    return regions


def read_process_memory_detail(pid: int, include_regions: bool = True) -> Optional[ProcessMemoryDetail]:
    """Read real PSS/USS/Shared/PrivateDirty and segment breakdown from Linux /proc."""
    rollup_txt = _read_text(f"/proc/{pid}/smaps_rollup")
    status_txt = _read_text(f"/proc/{pid}/status")
    if not rollup_txt and not status_txt:
        return None

    rollup = parse_smaps_rollup_text(rollup_txt) if rollup_txt else {}
    status_vals = parse_smaps_rollup_text(status_txt) if status_txt else {}

    rss_mb = rollup.get("Rss", status_vals.get("VmRSS", 0.0))
    shared_clean = rollup.get("Shared_Clean", 0.0)
    shared_dirty = rollup.get("Shared_Dirty", 0.0)
    private_clean = rollup.get("Private_Clean", 0.0)
    private_dirty = rollup.get("Private_Dirty", 0.0)
    shared_mb = shared_clean + shared_dirty
    uss_mb = private_clean + private_dirty
    pss_mb = rollup.get("Pss", 0.0)
    if pss_mb <= 0.0 and rss_mb > 0.0:
        # Fallback if smaps_rollup unreadable due to permissions
        anon_est = status_vals.get("RssAnon", rss_mb * 0.72)
        file_est = status_vals.get("RssFile", rss_mb * 0.28)
        uss_mb = anon_est
        shared_mb = file_est
        pss_mb = anon_est + file_est * 0.5

    anon_mb = rollup.get("Anonymous", status_vals.get("RssAnon", private_dirty))
    file_backed_mb = max(0.0, rss_mb - anon_mb)
    swap_mb = rollup.get("Swap", status_vals.get("VmSwap", 0.0))
    vms_mb = status_vals.get("VmSize", 0.0)

    regions: List[MemoryRegionSummary] = []
    if include_regions:
        smaps_txt = _read_text(f"/proc/{pid}/smaps")
        if smaps_txt:
            regions = parse_smaps_regions(smaps_txt)[:24]

    return ProcessMemoryDetail(
        pid=pid,
        rss_mb=round(rss_mb, 2),
        pss_mb=round(pss_mb, 2),
        uss_mb=round(uss_mb, 2),
        shared_mb=round(shared_mb, 2),
        private_clean_mb=round(private_clean, 2),
        private_dirty_mb=round(private_dirty, 2),
        anon_mb=round(anon_mb, 2),
        file_backed_mb=round(file_backed_mb, 2),
        swap_mb=round(swap_mb, 2),
        vms_mb=round(vms_mb, 2),
        regions=regions,
    )
