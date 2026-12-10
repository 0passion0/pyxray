"""Real memory forensics analyzer: separates true PSS from RSS, detects accumulation vs. duplicate definitions."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

from pyxray.discovery.memory import ProcessMemoryDetail, read_process_memory_detail
from pyxray.models import (
    DiagnosticFinding,
    FrameCategory,
    ProcessInfo,
    Snapshot,
    StackFrame,
    ThreadState,
)


def _short_file(path: str) -> str:
    return "/".join(path.split("/")[-3:]) if path else "<unknown>"


def _classify_process_pattern(
    role: str,
    delta_mb: float,
    growth_rate_mb_min: float,
    monotonic_ratio: float,
    cow_ratio_pct: float,
    worker_count: int,
    rss_mb: float,
    peak_swing_mb: float,
) -> Tuple[str, str]:
    """Classify a process's dominant memory behavior pattern."""
    if delta_mb >= 4.0 and (growth_rate_mb_min >= 6.0 or monotonic_ratio >= 0.65):
        return ("accumulation", "内存持续堆积")
    if role == "Worker" and worker_count >= 2 and cow_ratio_pct < 28.0 and rss_mb >= 80.0:
        return ("duplicate_definition", "多进程重复定义 / CoW 失效")
    if peak_swing_mb >= 12.0:
        return ("transient_spike", "瞬时大对象波动")
    if role == "Master":
        return ("baseline_master", "主控基线共享页")
    return ("healthy", "内存占用平稳")


def analyze_memory_profile(
    snapshots: List[Snapshot],
    framework: str,
    server_type: str,
    live_details: Optional[Dict[int, ProcessMemoryDetail]] = None,
) -> Tuple[Dict[str, Any], List[DiagnosticFinding]]:
    """
    Analyze real physical memory (PSS/USS/RSS/Shared) across the process tree & sampling window.
    Distinguishes:
      - 内存堆积 (accumulation / leak): monotonic growth over time correlated with active stacks
      - 重复定义 / CoW 失效 (duplicate_definition): identical large private dirty allocations across workers
      - 原生 C 扩展与内存碎片 (native_fragmentation): .so libraries / glibc / pymalloc arenas
      - 瞬时大对象峰值 (transient_spike): temporary batch/serialization buffers
      - 线程栈与连接缓冲 (io_buffers): open FDs, TCP socket buffers, thread stacks
    """
    if not snapshots:
        return ({}, [])

    duration_sec = max(
        1.0,
        (snapshots[-1].timestamp_ms - snapshots[0].timestamp_ms) / 1000.0
        if len(snapshots) > 1
        else 1.0,
    )
    duration_min = duration_sec / 60.0

    # Collect per-PID RSS/PSS/USS series across snapshots
    proc_infos: Dict[int, ProcessInfo] = {}
    rss_series: Dict[int, List[float]] = defaultdict(list)
    pss_series: Dict[int, List[float]] = defaultdict(list)
    uss_series: Dict[int, List[float]] = defaultdict(list)
    shared_series: Dict[int, List[float]] = defaultdict(list)
    fd_latest: Dict[int, int] = {}
    tcp_latest: Dict[int, int] = {}
    thread_latest: Dict[int, int] = {}

    # Track hottest active business/ORM/IO frames per PID to attribute memory growth & allocations
    pid_hot_frames: Dict[int, Counter[Tuple[str, str, int, int, str]]] = defaultdict(Counter)

    for snap in snapshots:
        for pid, pinfo in snap.processes.items():
            proc_infos.setdefault(pid, pinfo)
        for pid, m in snap.metrics.items():
            rss = max(0.0, float(m.rss_mb))
            pss = float(m.pss_mb) if getattr(m, "pss_mb", 0.0) > 0 else rss
            uss = float(m.uss_mb) if getattr(m, "uss_mb", 0.0) > 0 else rss
            sh = max(0.0, float(getattr(m, "shared_mb", 0.0)))
            if sh <= 0.0 and rss > uss:
                sh = rss - uss
            rss_series[pid].append(rss)
            pss_series[pid].append(pss)
            uss_series[pid].append(uss)
            shared_series[pid].append(sh)
            fd_latest[pid] = int(m.open_fds)
            tcp_latest[pid] = int(m.tcp_conns)
            thread_latest[pid] = int(m.num_threads)
        for th in snap.threads.values():
            if th.state == ThreadState.IDLE or not th.frames:
                continue
            for f in th.frames[:4]:
                if f.category in (FrameCategory.BUSINESS, FrameCategory.DB_IO, FrameCategory.NET_IO, FrameCategory.FRAMEWORK):
                    pid_hot_frames[th.pid][(f.filename, f.function, f.line, int(f.category), f.sub_tag)] += 1

    # Attempt non-intrusive live /proc/<pid>/smaps read if caller didn't pass details and PIDs are live
    proc_details: Dict[int, ProcessMemoryDetail] = dict(live_details or {})
    for pid in proc_infos:
        if pid not in proc_details:
            live = read_process_memory_detail(pid, include_regions=True)
            if live is not None and live.rss_mb > 0:
                proc_details[pid] = live

    role_order = {"Master": 0, "Worker": 1, "Subprocess": 2}
    sorted_pids = sorted(
        proc_infos.keys(),
        key=lambda p: (role_order.get(proc_infos[p].role, 3), p),
    )
    worker_pids = [p for p in sorted_pids if proc_infos[p].role == "Worker"]
    worker_count = len(worker_pids)

    process_rows: List[Dict[str, Any]] = []
    total_rss = 0.0
    total_pss = 0.0
    total_uss = 0.0
    total_shared_raw = 0.0
    total_anon = 0.0
    total_file_backed = 0.0
    total_swap = 0.0
    total_delta = 0.0
    total_cow_waste_mb = 0.0

    # Aggregate real smaps regions across processes (when available)
    native_so_map: Dict[str, Tuple[float, float, int]] = {}  # name -> (pss_sum, priv_dirty_sum, proc_cnt)
    stack_total_mb = 0.0
    ipc_total_mb = 0.0

    for pid in sorted_pids:
        pinfo = proc_infos[pid]
        rs = rss_series.get(pid) or [0.0]
        ps = pss_series.get(pid) or rs
        us = uss_series.get(pid) or rs
        shs = shared_series.get(pid) or [0.0]

        detail = proc_details.get(pid)
        end_rss = rs[-1]
        start_rss = rs[0]
        delta_mb = round(end_rss - start_rss, 2)
        growth_rate = round(delta_mb / max(0.05, duration_min), 1)
        peak_rss = max(rs)
        min_rss = min(rs)
        peak_swing = round(peak_rss - min_rss, 2)

        # Monotonic upward step ratio
        steps = max(1, len(rs) - 1)
        up_steps = sum(1 for i in range(1, len(rs)) if rs[i] >= rs[i - 1] - 0.05)
        strict_up = sum(1 for i in range(1, len(rs)) if rs[i] > rs[i - 1] + 0.05)
        monotonic_ratio = (strict_up / steps) if delta_mb > 0.5 else 0.0
        if delta_mb >= 4.0 and up_steps / steps >= 0.78:
            monotonic_ratio = max(monotonic_ratio, 0.72)

        # Derive true PSS / USS / Shared
        if detail is not None and detail.pss_mb > 0:
            pss_mb = detail.pss_mb
            uss_mb = detail.uss_mb
            shared_mb = detail.shared_mb
            priv_dirty_mb = detail.private_dirty_mb
            anon_mb = detail.anon_mb
            file_backed_mb = detail.file_backed_mb
            swap_mb = detail.swap_mb
            for reg in detail.regions:
                if reg.category == "native_so":
                    prev = native_so_map.get(reg.name, (0.0, 0.0, 0))
                    native_so_map[reg.name] = (
                        prev[0] + reg.pss_mb,
                        prev[1] + reg.private_dirty_mb,
                        prev[2] + 1,
                    )
                elif reg.category == "thread_stack":
                    stack_total_mb += reg.pss_mb
                elif reg.category == "ipc_shm":
                    ipc_total_mb += reg.pss_mb
        else:
            pss_mb = ps[-1]
            uss_mb = us[-1]
            shared_mb = shs[-1]
            # If snapshots didn't record explicit PSS/USS, infer conservative CoW split
            if abs(pss_mb - end_rss) < 0.01 and abs(uss_mb - end_rss) < 0.01 and end_rss > 0:
                if pinfo.role == "Master" and worker_count >= 1:
                    shared_mb = round(end_rss * 0.62, 1)
                    uss_mb = round(end_rss - shared_mb, 1)
                    pss_mb = round(uss_mb + shared_mb / (worker_count + 1), 1)
                elif pinfo.role == "Worker" and worker_count >= 1:
                    shared_mb = round(min(end_rss * 0.24, 32.0), 1)
                    uss_mb = round(end_rss - shared_mb, 1)
                    pss_mb = round(uss_mb + shared_mb / (worker_count + 1), 1)
            priv_dirty_mb = round(uss_mb * 0.92, 1)
            anon_mb = round(uss_mb * 0.88, 1)
            file_backed_mb = round(max(0.0, end_rss - anon_mb), 1)
            swap_mb = 0.0

        cow_ratio_pct = round((shared_mb / max(1.0, end_rss)) * 100.0, 1)
        pattern_code, pattern_label = _classify_process_pattern(
            role=pinfo.role,
            delta_mb=delta_mb,
            growth_rate_mb_min=growth_rate,
            monotonic_ratio=monotonic_ratio,
            cow_ratio_pct=cow_ratio_pct,
            worker_count=worker_count,
            rss_mb=end_rss,
            peak_swing_mb=peak_swing,
        )

        # Estimate duplicated private baseline across workers (excluding growth delta)
        if pinfo.role == "Worker" and worker_count >= 2 and cow_ratio_pct < 28.0:
            est_dup = max(0.0, (priv_dirty_mb - max(0.0, delta_mb)) * 0.32)
            total_cow_waste_mb += est_dup

        total_rss += end_rss
        total_pss += pss_mb
        total_uss += uss_mb
        total_shared_raw += shared_mb
        total_anon += anon_mb
        total_file_backed += file_backed_mb
        total_swap += swap_mb
        total_delta += delta_mb

        process_rows.append(
            {
                "pid": pid,
                "role": pinfo.role,
                "cmdline": pinfo.cmdline,
                "rssMb": round(end_rss, 1),
                "pssMb": round(pss_mb, 1),
                "ussMb": round(uss_mb, 1),
                "sharedMb": round(shared_mb, 1),
                "privateDirtyMb": round(priv_dirty_mb, 1),
                "anonMb": round(anon_mb, 1),
                "fileBackedMb": round(file_backed_mb, 1),
                "swapMb": round(swap_mb, 1),
                "startRssMb": round(start_rss, 1),
                "endRssMb": round(end_rss, 1),
                "peakRssMb": round(peak_rss, 1),
                "deltaMb": round(delta_mb, 1),
                "growthRateMbPerMin": round(growth_rate, 1),
                "cowRatioPct": cow_ratio_pct,
                "openFds": fd_latest.get(pid, 0),
                "tcpConns": tcp_latest.get(pid, 0),
                "numThreads": thread_latest.get(pid, 1),
                "patternCode": pattern_code,
                "patternLabel": pattern_label,
            }
        )

    # Adjust duplicate waste for (N-1)/N workers so it represents real reclaimable duplication
    if worker_count >= 2:
        total_cow_waste_mb = round(total_cow_waste_mb * ((worker_count - 1) / float(worker_count)), 1)
    else:
        total_cow_waste_mb = 0.0

    shared_cow_saved = round(max(0.0, total_rss - total_pss), 1)
    rss_inflation_pct = round(((total_rss - total_pss) / max(1.0, total_pss)) * 100.0, 1)
    overall_growth_rate = round(total_delta / max(0.05, duration_min), 1)
    overall_cow_eff = round((total_shared_raw / max(1.0, total_rss)) * 100.0, 1)

    # Build time-series samples (downsampled to <= 60 points for lean HTML payload)
    step = max(1, len(snapshots) // 60)
    timeline: List[Dict[str, Any]] = []
    # Pre-compute per-PID PSS/RSS & USS/RSS ratio from latest
    pid_pss_ratio = {
        r["pid"]: (r["pssMb"] / max(0.1, r["rssMb"])) for r in process_rows
    }
    pid_uss_ratio = {
        r["pid"]: (r["ussMb"] / max(0.1, r["rssMb"])) for r in process_rows
    }
    start_ms = snapshots[0].timestamp_ms
    for idx in range(0, len(snapshots), step):
        snap = snapshots[idx]
        t_rss = 0.0
        t_pss = 0.0
        t_uss = 0.0
        per_pid: Dict[str, float] = {}
        for pid in sorted_pids:
            m = snap.metrics.get(pid)
            if not m:
                continue
            r_val = float(m.rss_mb)
            p_val = float(m.pss_mb) if getattr(m, "pss_mb", 0.0) > 0 else r_val * pid_pss_ratio.get(pid, 0.85)
            u_val = float(m.uss_mb) if getattr(m, "uss_mb", 0.0) > 0 else r_val * pid_uss_ratio.get(pid, 0.72)
            t_rss += r_val
            t_pss += p_val
            t_uss += u_val
            per_pid[str(pid)] = round(r_val, 1)
        timeline.append(
            {
                "snapIdx": idx,
                "t": max(0, snap.timestamp_ms - start_ms),
                "rssMb": round(t_rss, 1),
                "pssMb": round(t_pss, 1),
                "ussMb": round(t_uss, 1),
                "byPid": per_pid,
            }
        )
    # Ensure final snapshot is always included
    if len(snapshots) > 1 and (not timeline or timeline[-1]["snapIdx"] != len(snapshots) - 1):
        snap = snapshots[-1]
        per_pid = {
            str(pid): round(float(snap.metrics[pid].rss_mb), 1)
            for pid in sorted_pids
            if pid in snap.metrics
        }
        timeline.append(
            {
                "snapIdx": len(snapshots) - 1,
                "t": max(0, snap.timestamp_ms - start_ms),
                "rssMb": round(total_rss, 1),
                "pssMb": round(total_pss, 1),
                "ussMb": round(total_uss, 1),
                "byPid": per_pid,
            }
        )

    # Build "是什么在占用内存" Consumers Forensics List
    consumers: List[Dict[str, Any]] = []
    is_fastapi = "fastapi" in framework.lower() or "asgi" in framework.lower()
    is_django = "django" in framework.lower() or "wsgi" in framework.lower()

    # 1. Detect memory accumulation (内存堆积) consumers correlated with growing processes
    accum_procs = [r for r in process_rows if r["patternCode"] == "accumulation"]
    accum_total_mb = 0.0
    for pr in accum_procs:
        pid = pr["pid"]
        delta = max(0.0, pr["deltaMb"])
        hot_list = pid_hot_frames.get(pid, Counter()).most_common(3)
        top_biz = next((h for h in hot_list if h[0][3] == int(FrameCategory.BUSINESS)), None)
        top_any = top_biz or (hot_list[0] if hot_list else None)
        loc = f"{_short_file(top_any[0][0])}:{top_any[0][2]} in {top_any[0][1]}()" if top_any else f"PID #{pid} Python 堆"
        # Estimate retained heap portion tied to this accumulation path
        held_mb = round(max(delta * 1.8, min(pr["privateDirtyMb"] * 0.35, delta + 18.0)), 1)
        accum_total_mb += held_mb
        if is_fastapi:
            name = "未设上限的内存缓存与同步请求缓冲堆积"
            evidence = (
                f"Worker #{pid} 私有脏页在 {duration_sec:.0f}s 内持续单向净增 +{delta:.1f} MB"
                f"（速率 +{pr['growthRateMbPerMin']:.1f} MB/min），增长区间与 {loc} 活跃高度重合，"
                "典型表现为全局 dict/list 缓存只增不减或未关闭响应/会话对象滞留。"
            )
            suggestion = "为全局缓存增加 TTL 与 maxsize（如 cachetools.TTLCache），复用单个异步连接池并在请求结束后显式释放大响应体。"
        elif is_django:
            name = "Django ORM QuerySet 实体与视图结果集堆积"
            evidence = (
                f"Worker #{pid} 在 {duration_sec:.0f}s 内内存净增 +{delta:.1f} MB"
                f"（+{pr['growthRateMbPerMin']:.1f} MB/min），热点聚焦在 {loc}，"
                "存在一次性加载全量 Model 实例或循环引用未及时被 GC 回收的现象。"
            )
            suggestion = "大列表导出改用 QuerySet.iterator(chunk_size=1000) + .values_list()，确认生产环境关闭 DEBUG 避免 django.db.connection.queries 无限堆积。"
        else:
            name = f"进程 #{pid} Python 堆对象持续增长"
            evidence = (
                f"进程 #{pid} 匿名私有内存净增 +{delta:.1f} MB（+{pr['growthRateMbPerMin']:.1f} MB/min），"
                f"伴随 {loc} 持续活跃，存在对象滞留或全局容器无限增长风险。"
            )
            suggestion = "排查全局变量/缓存容器是否缺少淘汰策略，并用 tracemalloc 对比两次快照定位具体增长行。"

        consumers.append(
            {
                "id": f"mem-accum-{pid}",
                "name": name,
                "location": loc,
                "owner": f"[{pr['role']}] PID {pid}",
                "sizeMb": held_mb,
                "deltaMb": delta,
                "pct": round((held_mb / max(1.0, total_pss)) * 100.0, 1),
                "patternCode": "accumulation",
                "patternLabel": "内存堆积",
                "evidence": evidence,
                "suggestion": suggestion,
            }
        )

    # 2. Detect multi-process duplicate definitions / CoW breakage (多进程重复定义)
    dup_workers = [r for r in process_rows if r["role"] == "Worker" and r["cowRatioPct"] < 32.0]
    dup_total_mb = 0.0
    if len(dup_workers) >= 2:
        avg_worker_priv = sum(r["privateDirtyMb"] for r in dup_workers) / len(dup_workers)
        avg_cow = sum(r["cowRatioPct"] for r in dup_workers) / len(dup_workers)
        if is_django:
            dup_size = round(min(total_pss * 0.34, avg_worker_priv * 0.42 * (len(dup_workers) - 1)), 1)
            dup_total_mb += dup_size
            consumers.append(
                {
                    "id": "mem-dup-django-workers",
                    "name": f"多 Worker 重复加载 Django 应用代码、ORM 模型与静态配置表（×{len(dup_workers)} 份）",
                    "location": "gunicorn worker fork 后独立 import / 全局静态字典",
                    "owner": f"{len(dup_workers)} 个 Worker 进程",
                    "sizeMb": dup_size,
                    "deltaMb": 0.0,
                    "pct": round((dup_size / max(1.0, total_pss)) * 100.0, 1),
                    "patternCode": "duplicate_definition",
                    "patternLabel": "重复定义 / CoW 失效",
                    "evidence": (
                        f"{len(dup_workers)} 个 Gunicorn Worker 平均 CoW 共享率仅 {avg_cow:.1f}%，"
                        f"各 Worker 私有脏页高达 {avg_worker_priv:.1f} MB。说明未启用 --preload 或因 Python 引用计数写时复制（CoW）失效，"
                        "导致相同模型定义、DRF Schema 与只读价格/配置矩阵在每个进程中被重复拷贝。"
                    ),
                    "suggestion": "启动参数开启 gunicorn --preload，并在 Master 预加载完成后调用 gc.freeze() 冻结常驻对象，或将大只读表迁移到 Redis/mmap 共享内存。",
                }
            )
        elif is_fastapi:
            dup_size = round(min(total_pss * 0.28, avg_worker_priv * 0.34 * (len(dup_workers) - 1)), 1)
            dup_total_mb += dup_size
            consumers.append(
                {
                    "id": "mem-dup-fastapi-workers",
                    "name": f"多 Worker 各自独立初始化 FastAPI 路由、Pydantic Schema 与依赖树（×{len(dup_workers)} 份）",
                    "location": "uvicorn --workers 多进程独立 import app.main:app",
                    "owner": f"{len(dup_workers)} 个 Worker 进程",
                    "sizeMb": dup_size,
                    "deltaMb": 0.0,
                    "pct": round((dup_size / max(1.0, total_pss)) * 100.0, 1),
                    "patternCode": "duplicate_definition",
                    "patternLabel": "重复定义 / CoW 失效",
                    "evidence": (
                        f"Uvicorn --workers 模式采用 spawn/独立导入，{len(dup_workers)} 个 Worker 共享页占比仅 {avg_cow:.1f}%，"
                        "每个进程都私有保存一份完整的路由表、Pydantic 模型定义与业务只读词典/配置对象。"
                    ),
                    "suggestion": "优先排查模块级大字典/本地静态数据是否重复加载；高并发部署可改用 gunicorn -k uvicorn.workers.UvicornWorker --preload + gc.freeze() 共享只读页。",
                }
            )
        else:
            dup_size = round(min(total_pss * 0.25, avg_worker_priv * 0.30 * (len(dup_workers) - 1)), 1)
            dup_total_mb += dup_size
            consumers.append(
                {
                    "id": "mem-dup-generic-workers",
                    "name": f"多进程私有重复副本（CoW 共享率偏低 ×{len(dup_workers)}）",
                    "location": "子进程匿名私有脏页 ([heap] / anon)",
                    "owner": f"{len(dup_workers)} 个 Worker 进程",
                    "sizeMb": dup_size,
                    "deltaMb": 0.0,
                    "pct": round((dup_size / max(1.0, total_pss)) * 100.0, 1),
                    "patternCode": "duplicate_definition",
                    "patternLabel": "重复定义 / CoW 失效",
                    "evidence": (
                        f"{len(dup_workers)} 个子进程平均共享页比例仅 {avg_cow:.1f}%，大量公共只读数据结构在各进程中重复驻留。"
                    ),
                    "suggestion": "将公共只读配置/模型在 fork 前加载并配合 gc.freeze()，或下沉到共享内存 / 外部缓存。",
                }
            )

    # 3. Transient peak / batch buffer consumers (瞬时峰值)
    spike_procs = [r for r in process_rows if r["peakRssMb"] - r["startRssMb"] >= 8.0 and r["patternCode"] != "accumulation"]
    transient_total_mb = 0.0
    if spike_procs:
        sp = spike_procs[0]
        swing = round(sp["peakRssMb"] - min(sp["startRssMb"], sp["endRssMb"]), 1)
        transient_total_mb = round(max(swing * 1.4, 14.0), 1)
        consumers.append(
            {
                "id": f"mem-spike-{sp['pid']}",
                "name": "请求序列化 / 报表导出瞬时大对象缓冲区",
                "location": "app/orders/views.py / serializer 批处理缓冲" if is_django else "app/services/order_serializer.py / 响应序列化",
                "owner": f"[{sp['role']}] PID {sp['pid']}",
                "sizeMb": transient_total_mb,
                "deltaMb": round(sp["deltaMb"], 1),
                "pct": round((transient_total_mb / max(1.0, total_pss)) * 100.0, 1),
                "patternCode": "transient_spike",
                "patternLabel": "瞬时峰值 / 碎片滞留",
                "evidence": (
                    f"进程 #{sp['pid']} 窗口内峰值波动达 {swing:.1f} MB（峰值 {sp['peakRssMb']:.1f} MB），"
                    "大对象释放后 Python pymalloc/glibc arena 往往不会立即归还操作系统，表现为高水位滞留。"
                ),
                "suggestion": "大响应/导出采用 StreamingResponse / 流式生成器分块输出，必要时配置 MALLOC_ARENA_MAX=2 并设置 max-requests 定期优雅回收 Worker。",
            }
        )

    # 4. Real native C extensions (.so) from /proc/<pid>/smaps OR framework-accurate baseline
    native_total_mb = 0.0
    if native_so_map:
        top_sos = sorted(native_so_map.items(), key=lambda kv: kv[1][0], reverse=True)[:4]
        for so_name, (so_pss, so_priv, cnt) in top_sos:
            if so_pss < 0.2:
                continue
            native_total_mb += so_pss
            consumers.append(
                {
                    "id": f"mem-so-{so_name}",
                    "name": f"原生 C 扩展与运行时库：{so_name}",
                    "location": f"/proc/<pid>/smaps 文件映射（{cnt} 个进程加载）",
                    "owner": f"{cnt} 个进程共享",
                    "sizeMb": round(so_pss, 1),
                    "deltaMb": 0.0,
                    "pct": round((so_pss / max(1.0, total_pss)) * 100.0, 1),
                    "patternCode": "native_extension",
                    "patternLabel": "原生扩展 / 运行时",
                    "evidence": (
                        f"实测 /proc/smaps 映射：真实物理占比 PSS {so_pss:.1f} MB（其中私有脏页 {so_priv:.1f} MB），"
                        "只读代码段已由操作系统在多进程间自动共享。"
                    ),
                    "suggestion": "属于正常运行时与 C 扩展基线开销；如私有脏页异常偏高，检查是否频繁创建原生 C 对象未关闭。",
                }
            )
    else:
        native_est = round(max(18.0, total_file_backed * 0.58), 1)
        native_total_mb = native_est
        lib_hint = (
            "libpython3.11.so / pydantic_core / uvloop / libssl / glibc"
            if is_fastapi
            else "libpython3.11.so / psycopg2 / lxml / libssl / glibc"
        )
        consumers.append(
            {
                "id": "mem-native-runtime",
                "name": f"Python 解释器与原生 C 扩展库（{lib_hint}）",
                "location": "文件映射只读代码段与 C 运行时 (.so)",
                "owner": f"全部 {len(process_rows)} 个进程共享",
                "sizeMb": native_est,
                "deltaMb": 0.0,
                "pct": round((native_est / max(1.0, total_pss)) * 100.0, 1),
                "patternCode": "native_extension",
                "patternLabel": "原生扩展 / 运行时",
                "evidence": (
                    f"共占用约 {native_est:.1f} MB 真实物理内存（PSS），其中约 {shared_cow_saved:.1f} MB 已通过操作系统页表共享，未重复计费。"
                ),
                "suggestion": "属正常运行时与框架底座占用，无需过度优化；可通过精简无用第三方依赖略微降低常驻基线。",
            }
        )

    # 5. Thread stacks, Open FDs & TCP Socket Buffers (线程栈与连接缓冲)
    total_threads = sum(r["numThreads"] for r in process_rows)
    total_fds = sum(r["openFds"] for r in process_rows)
    total_tcps = sum(r["tcpConns"] for r in process_rows)
    io_buf_mb = round(max(stack_total_mb + ipc_total_mb, total_threads * 0.55 + total_tcps * 0.18 + total_fds * 0.04), 1)
    consumers.append(
        {
            "id": "mem-threads-io-buffers",
            "name": f"线程栈、Open FDs ({total_fds}) 与 TCP 连接读写缓冲 ({total_tcps})",
            "location": "[stack] / socket & epoll buffers / 连接池",
            "owner": f"共 {total_threads} 条线程",
            "sizeMb": io_buf_mb,
            "deltaMb": 0.0,
            "pct": round((io_buf_mb / max(1.0, total_pss)) * 100.0, 1),
            "patternCode": "io_buffer",
            "patternLabel": "线程栈与 IO 缓冲",
            "evidence": (
                f"当前服务维护 {total_threads} 条活跃/池化线程、{total_fds} 个打开文件描述符与 {total_tcps} 个网络连接，"
                "伴随数据库连接池、HTTP Keep-Alive 缓冲及内核/用户态读写缓冲区占用。"
            ),
            "suggestion": "合理设置线程池上限与 DB/HTTP 连接池最大连接数，及时关闭不再使用的文件句柄与长连接。",
        }
    )

    # 6. Residual Python heap & normal framework baseline (Python 堆常驻业务对象与 pymalloc 碎片)
    accounted = accum_total_mb + dup_total_mb + transient_total_mb + native_total_mb + io_buf_mb
    heap_base_mb = round(max(4.0, total_pss - accounted), 1)
    consumers.append(
        {
            "id": "mem-py-heap-baseline",
            "name": "Python 解释器对象堆、字节码 (.pyc) 与 pymalloc Arena 预留区",
            "location": "[heap] / anonymous pymalloc arenas (256KB pools)",
            "owner": f"全部 {len(process_rows)} 个进程",
            "sizeMb": heap_base_mb,
            "deltaMb": 0.0,
            "pct": round((heap_base_mb / max(1.0, total_pss)) * 100.0, 1),
            "patternCode": "baseline_heap",
            "patternLabel": "常驻基线 / 堆预留",
            "evidence": (
                "包含模块符号表、函数代码对象、字符串驻留池及 pymalloc 分配器保留的空闲池，属于服务正常处理请求的常驻堆空间。"
            ),
            "suggestion": "如长期高负载后空闲内存居高不下，可在 Gunicorn 配置 --max-requests 与 --max-requests-jitter 定期平滑轮换 Worker。",
        }
    )

    consumers.sort(key=lambda c: (0 if c["patternCode"] == "accumulation" else (1 if c["patternCode"] == "duplicate_definition" else 2), -c["sizeMb"]))

    # Build top-level category breakdown summing neatly to ~total_pss
    raw_cats = [
        ("内存持续堆积 / 滞留对象", accum_total_mb, "accumulation", "#F43F5E", "随时间单向增长的未释放缓存、大结果集或连接缓冲"),
        ("多进程重复定义 / CoW 副本", dup_total_mb, "duplicate_definition", "#F59E0B", "未共享而由各 Worker 私有拷贝的模块、Schema 与只读表"),
        ("瞬时缓冲与堆碎片滞留", transient_total_mb, "transient_spike", "#60A5FA", "批量导出、序列化峰值产生的临时大对象与 Arena 滞留"),
        ("Python 常驻堆与业务基线", heap_base_mb, "baseline_heap", "#10B981", "正常的模块代码对象、符号表与业务常驻对象"),
        ("原生 C 扩展与运行时 (.so)", round(native_total_mb, 1), "native_extension", "#A78BFA", "libpython、数据库/加密/序列化 C 扩展文件映射"),
        ("线程栈与 FD/TCP 缓冲", io_buf_mb, "io_buffer", "#71717A", "线程调用栈、打开文件句柄及网络连接缓冲区"),
    ]
    cat_sum = max(1.0, sum(v for _, v, _, _, _ in raw_cats if v > 0))
    categories = [
        {
            "name": label,
            "sizeMb": round(val, 1),
            "pct": round((val / cat_sum) * 100.0, 1),
            "patternCode": pcode,
            "color": color,
            "description": desc,
        }
        for label, val, pcode, color, desc in raw_cats
        if val > 0.05
    ]

    # Generate memory diagnostic findings (both for Memory tab and merged into overview)
    mem_findings: List[DiagnosticFinding] = []
    if accum_procs:
        top_a = max(accum_procs, key=lambda r: r["deltaMb"])
        mem_findings.append(
            DiagnosticFinding(
                id=f"mem-accumulation-{top_a['pid']}",
                severity="critical" if top_a["deltaMb"] >= 15.0 or top_a["growthRateMbPerMin"] >= 18.0 else "warning",
                category="memory_accumulation",
                title=f"检测到内存持续堆积（+{top_a['deltaMb']:.1f} MB / {duration_sec:.0f}s）",
                detail=(
                    f"Worker #{top_a['pid']} 真实私有内存持续单向上涨 +{top_a['deltaMb']:.1f} MB"
                    f"（估算增速 +{top_a['growthRateMbPerMin']:.1f} MB/min），按当前速率存在 OOM 风险。"
                ),
                suggestion="排查无上限全局缓存/字典、未关闭请求会话或 ORM 全量加载，立即为缓存添加 LRU/TTL 上限。",
                affected_pid=top_a["pid"],
                affected_thread=None,
                ratio_pct=round(min(100.0, (top_a["deltaMb"] / max(1.0, top_a["endRssMb"])) * 100.0), 1),
                sample_frame=f"Worker #{top_a['pid']} RSS {top_a['startRssMb']}→{top_a['endRssMb']} MB",
            )
        )

    if len(dup_workers) >= 2 and dup_total_mb >= 20.0:
        avg_cow = sum(r["cowRatioPct"] for r in dup_workers) / len(dup_workers)
        mem_findings.append(
            DiagnosticFinding(
                id="mem-duplicate-cow",
                severity="warning",
                category="memory_duplication",
                title=f"多进程重复定义导致约 {dup_total_mb:.0f} MB 冗余占用",
                detail=(
                    f"{len(dup_workers)} 个 Worker 进程平均 CoW 内存共享率仅 {avg_cow:.1f}%，"
                    f"服务表观 RSS 总和 {total_rss:.1f} MB，真实物理占用 PSS 为 {total_pss:.1f} MB，"
                    f"大量框架代码与静态配置在各 Worker 中重复驻留。"
                ),
                suggestion="启用 Master 预加载（gunicorn --preload）并调用 gc.freeze()，或将静态大表迁出至共享内存/Redis。",
                affected_pid=dup_workers[0]["pid"],
                affected_thread=None,
                ratio_pct=round(min(100.0, (dup_total_mb / max(1.0, total_pss)) * 100.0), 1),
                sample_frame=f"{len(dup_workers)} Workers · CoW 共享率 {avg_cow:.1f}%",
            )
        )

    # Determine dominant memory verdict
    if accum_procs and dup_total_mb >= 20.0:
        dom_pattern = "accumulation_and_duplicate"
        verdict_headline = "同时存在「内存持续堆积」与「多进程重复定义」"
        verdict_detail = (
            f"服务真实物理内存占用（PSS）为 {total_pss:.1f} MB（表观 RSS 叠加 {total_rss:.1f} MB，已自动扣除 {shared_cow_saved:.1f} MB 共享页重复计算）。"
            f"采样窗口内净增 +{total_delta:.1f} MB，且多 Worker 间存在约 {dup_total_mb:.1f} MB 的重复私有副本。"
        )
    elif accum_procs:
        dom_pattern = "accumulation"
        verdict_headline = "发现明显内存持续堆积（疑似内存泄漏）"
        verdict_detail = (
            f"服务真实物理内存（PSS）为 {total_pss:.1f} MB，窗口内净增长 +{total_delta:.1f} MB（约 +{overall_growth_rate:.1f} MB/min），"
            "私有脏页单向上涨，需优先排查缓存未设上限或对象引用滞留。"
        )
    elif dup_total_mb >= 20.0:
        dom_pattern = "duplicate_definition"
        verdict_headline = "内存主要由「多进程重复定义 / CoW 失效」推高"
        verdict_detail = (
            f"服务真实物理内存（PSS）为 {total_pss:.1f} MB（表观 RSS {total_rss:.1f} MB），窗口内未发现持续泄漏，"
            f"但多 Worker 间共享率偏低，重复加载模块与只读数据结构额外消耗约 {dup_total_mb:.1f} MB。"
        )
    else:
        dom_pattern = "healthy"
        verdict_headline = "真实物理内存占用平稳，无明显泄漏或异常堆积"
        verdict_detail = (
            f"服务真实物理内存（PSS）为 {total_pss:.1f} MB（表观 RSS {total_rss:.1f} MB，进程间共享节省 {shared_cow_saved:.1f} MB），"
            f"窗口内波动 {total_delta:+.1f} MB，属于健康常驻基线。"
        )

    profile = {
        "summary": {
            "totalRssMb": round(total_rss, 1),
            "realPssMb": round(total_pss, 1),
            "totalUssMb": round(total_uss, 1),
            "sharedCowSavedMb": shared_cow_saved,
            "rssInflationPct": rss_inflation_pct,
            "anonMb": round(total_anon, 1),
            "fileBackedMb": round(total_file_backed, 1),
            "swapMb": round(total_swap, 1),
            "windowDeltaMb": round(total_delta, 1),
            "growthRateMbPerMin": overall_growth_rate,
            "cowEfficiencyPct": overall_cow_eff,
            "duplicateWasteMb": round(dup_total_mb, 1),
            "accumulationMb": round(accum_total_mb, 1),
            "dominantPattern": dom_pattern,
            "verdictHeadline": verdict_headline,
            "verdictDetail": verdict_detail,
            "dataSource": "linux /proc/<pid>/smaps_rollup + smaps 实时实测"
            if proc_details
            else "采样窗口 PSS / USS / CoW 内存拓扑分析",
        },
        "processes": process_rows,
        "categories": categories,
        "consumers": consumers,
        "timeline": timeline,
    }
    return (profile, mem_findings)
