"""Intelligent diagnostic rule engine for Python, Django (WSGI), and FastAPI (ASGI)."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Dict, List, Optional, Tuple

from pyxray.models import (
    CATEGORY_LABELS,
    DiagnosticFinding,
    DiagnosticReport,
    FrameCategory,
    HotspotItem,
    Snapshot,
    StackFrame,
    ThreadState,
)


def _best_business_frame(frames: List[StackFrame]) -> Optional[StackFrame]:
    for f in frames:
        if f.category == FrameCategory.BUSINESS:
            return f
    return frames[0] if frames else None


def _frame_label(f: Optional[StackFrame], lang: str = "en") -> str:
    if f is None:
        return "未知位置" if lang == "zh" else "Unknown location"
    short_file = "/".join(f.filename.split("/")[-3:])
    return f"{short_file}:{f.line} in {f.function}"


def _stack_signature(frames: List[StackFrame]) -> Tuple[Tuple[str, str, int], ...]:
    return tuple((f.filename, f.function, f.line) for f in frames[:5])


def analyze_snapshots(
    snapshots: List[Snapshot],
    framework: str,
    server_type: str,
    stuck_threshold_sec: float = 5.0,
) -> DiagnosticReport:
    """Analyze a window of snapshots and produce bilingual (EN default + ZH) diagnostic conclusions & hotspot rankings."""
    if not snapshots:
        empty_en = {
            "summaryHeadline": "No snapshot data captured",
            "plainSummary": "No process stack snapshots were recorded yet. Verify the target service is running.",
        }
        empty_zh = {
            "summaryHeadline": "暂无采样数据",
            "plainSummary": "尚未采集到进程堆栈快照，请确认目标服务正在运行。",
        }
        return DiagnosticReport(
            health_level="healthy",
            summary_headline=empty_en["summaryHeadline"],
            plain_summary=empty_en["plainSummary"],
            i18n={"en": empty_en, "zh": empty_zh},
        )

    total_snaps = len(snapshots)
    duration_sec = max(
        0.5,
        (snapshots[-1].timestamp_ms - snapshots[0].timestamp_ms) / 1000.0
        if total_snaps > 1
        else 1.0,
    )
    findings: List[DiagnosticFinding] = []

    # Per-thread statistics across the sampling window
    thread_total: Counter[str] = Counter()
    thread_state_counts: Dict[str, Counter[ThreadState]] = defaultdict(Counter)
    thread_db_counts: Counter[str] = Counter()
    thread_net_counts: Counter[str] = Counter()
    thread_lock_counts: Counter[str] = Counter()
    thread_loop_block_counts: Counter[str] = Counter()
    thread_last_sig: Dict[str, Tuple[Tuple[str, str, int], ...]] = {}
    thread_run_start_ms: Dict[str, int] = {}
    thread_max_stuck_ms: Dict[str, Tuple[int, Optional[StackFrame], int]] = {}
    thread_sample_frame: Dict[str, Dict[str, StackFrame]] = defaultdict(dict)
    thread_pid: Dict[str, int] = {}
    thread_name: Dict[str, str] = {}

    # Aggregated hotspots (exclude idle frames)
    self_frame_counts: Counter[Tuple[str, str, int, int, str]] = Counter()
    incl_frame_counts: Counter[Tuple[str, str, int, int, str]] = Counter()
    total_active_thread_samples = 0

    for snap in snapshots:
        ts = snap.timestamp_ms
        for key, th in snap.threads.items():
            thread_total[key] += 1
            thread_pid[key] = th.pid
            thread_name[key] = th.name
            thread_state_counts[key][th.state] += 1

            biz = _best_business_frame(th.frames)
            sig = _stack_signature(th.frames)

            # Track suspected stuck thread (identical non-idle stack >= stuck_threshold_sec)
            if th.state != ThreadState.IDLE and sig:
                prev_sig = thread_last_sig.get(key)
                if prev_sig == sig:
                    elapsed_ms = ts - thread_run_start_ms.get(key, ts)
                    prev_max = thread_max_stuck_ms.get(key, (0, None, th.pid))
                    if elapsed_ms > prev_max[0]:
                        thread_max_stuck_ms[key] = (elapsed_ms, biz, th.pid)
                    if elapsed_ms >= int(stuck_threshold_sec * 1000) and th.state not in (
                        ThreadState.EVENT_LOOP_BLOCKED,
                    ):
                        th.state = ThreadState.SUSPECTED_STUCK
                else:
                    thread_last_sig[key] = sig
                    thread_run_start_ms[key] = ts
            else:
                thread_last_sig[key] = ()
                thread_run_start_ms[key] = ts

            if th.state == ThreadState.EVENT_LOOP_BLOCKED:
                thread_loop_block_counts[key] += 1
                if biz:
                    thread_sample_frame[key]["loop_block"] = biz

            if th.state == ThreadState.LOCK_WAIT or any(
                f.category == FrameCategory.LOCK for f in th.frames[:3]
            ):
                thread_lock_counts[key] += 1
                if biz:
                    thread_sample_frame[key]["lock"] = biz

            if any(f.category == FrameCategory.DB_IO for f in th.frames[:4]):
                thread_db_counts[key] += 1
                if biz:
                    thread_sample_frame[key]["db"] = biz

            if any(f.category == FrameCategory.NET_IO for f in th.frames[:4]):
                thread_net_counts[key] += 1
                if biz:
                    thread_sample_frame[key]["net"] = biz

            # Aggregate active frames for hotspots
            if th.state != ThreadState.IDLE and th.frames:
                total_active_thread_samples += 1
                top_f = th.frames[0]
                if top_f.category != FrameCategory.IDLE:
                    k_top = (top_f.filename, top_f.function, top_f.line, int(top_f.category), top_f.sub_tag)
                    self_frame_counts[k_top] += 1
                seen_in_stack = set()
                for f in th.frames:
                    if f.category == FrameCategory.IDLE:
                        continue
                    fk = (f.filename, f.function, f.line, int(f.category), f.sub_tag)
                    if fk not in seen_in_stack:
                        seen_in_stack.add(fk)
                        incl_frame_counts[fk] += 1

    # Rule 1: FastAPI / ASGI Event Loop Blocking (highest priority critical alert)
    for key, cnt in thread_loop_block_counts.most_common():
        total = max(1, thread_total[key])
        ratio = (cnt / total) * 100.0
        if ratio >= 8.0 or cnt >= 3:
            pid = thread_pid[key]
            frame = thread_sample_frame[key].get("loop_block")
            loc_en = _frame_label(frame, "en")
            loc_zh = _frame_label(frame, "zh")
            en_item = {
                "title": "FastAPI Event Loop Blocked by Synchronous Call",
                "detail": (
                    f"{thread_name[key]} on Worker #{pid} spent {ratio:.1f}% of samples executing "
                    f"a synchronous blocking call inside the ASGI event loop ({loc_en}), stalling all concurrent async requests."
                ),
                "suggestion": (
                    "Replace sync HTTP/DB clients with async drivers (httpx.AsyncClient / asyncpg), "
                    "or declare the endpoint as plain def / offload via asyncio.to_thread() to the AnyIO pool."
                ),
            }
            zh_item = {
                "title": "FastAPI 主事件循环被同步操作阻塞",
                "detail": (
                    f"Worker #{pid} 的 {thread_name[key]} 在采样期间有 {ratio:.1f}% 的时间"
                    f"在 ASGI 事件循环中直接执行同步阻塞调用（{loc_zh}），导致同进程内所有并发异步请求被整体卡住。"
                ),
                "suggestion": (
                    "将同步 HTTP/DB 客户端替换为 httpx.AsyncClient / asyncpg 等异步驱动，"
                    "或把该路由改为普通 def / 使用 asyncio.to_thread() 卸载到 AnyIO 线程池。"
                ),
            }
            findings.append(
                DiagnosticFinding(
                    id=f"fastapi-event-loop-block-{pid}",
                    severity="critical",
                    category="event_loop_blocking",
                    title=en_item["title"],
                    detail=en_item["detail"],
                    suggestion=en_item["suggestion"],
                    affected_pid=pid,
                    affected_thread=key,
                    ratio_pct=ratio,
                    sample_frame=loc_en,
                    i18n={"en": en_item, "zh": zh_item},
                )
            )

    # Rule 2: Suspected Stuck / Long-Blocking Thread (>= threshold sec)
    loop_blocked_keys = {f.affected_thread for f in findings if f.category == "event_loop_blocking"}
    for key, (max_ms, frame, pid) in sorted(
        thread_max_stuck_ms.items(), key=lambda x: x[1][0], reverse=True
    ):
        if key in loop_blocked_keys:
            continue
        if max_ms >= int(stuck_threshold_sec * 1000):
            sec = max_ms / 1000.0
            ratio = min(100.0, (sec / duration_sec) * 100.0)
            loc_en = _frame_label(frame, "en")
            loc_zh = _frame_label(frame, "zh")
            en_item = {
                "title": f"Suspected Stuck / Long-Blocked Thread ({sec:.1f}s unchanged)",
                "detail": (
                    f"Thread {thread_name[key]} in PID #{pid} remained on the exact same call stack "
                    f"({loc_en}) for {sec:.1f}s without entering an idle wait loop, indicating a stall or deadlock."
                ),
                "suggestion": "Audit downstream timeouts, database row locks/long transactions, or loop exit conditions.",
            }
            zh_item = {
                "title": f"检测到疑似卡死/长阻塞线程（连续 {sec:.1f}s 未推进）",
                "detail": (
                    f"进程 #{pid} 的线程 {thread_name[key]} 连续 {sec:.1f} 秒停留在同一调用栈"
                    f"（{loc_zh}）且未进入正常空闲循环，存在长阻塞或死锁风险。"
                ),
                "suggestion": "检查外部依赖超时设置（timeout）、数据库行锁/长事务或死循环退出条件。",
            }
            findings.append(
                DiagnosticFinding(
                    id=f"stuck-thread-{key.replace(':', '-')}",
                    severity="critical" if sec >= stuck_threshold_sec * 1.5 else "warning",
                    category="suspected_stuck",
                    title=en_item["title"],
                    detail=en_item["detail"],
                    suggestion=en_item["suggestion"],
                    affected_pid=pid,
                    affected_thread=key,
                    ratio_pct=ratio,
                    sample_frame=loc_en,
                    i18n={"en": en_item, "zh": zh_item},
                )
            )

    # Rule 3: Django ORM / Slow SQL Queries
    for key, cnt in thread_db_counts.most_common(3):
        total = max(1, thread_total[key])
        ratio = (cnt / total) * 100.0
        if ratio >= 15.0:
            pid = thread_pid[key]
            frame = thread_sample_frame[key].get("db")
            is_django = "django" in framework.lower()
            loc_en = _frame_label(frame, "en")
            loc_zh = _frame_label(frame, "zh")
            en_item = {
                "title": "High Django ORM / SQL Query Latency" if is_django else "High Database SQL Wait Ratio",
                "detail": (
                    f"Worker #{pid} ({thread_name[key]}) spent {ratio:.1f}% of the last {duration_sec:.0f}s "
                    f"waiting inside database queries ({loc_en})."
                ),
                "suggestion": (
                    "Inspect slow SQL queries and missing indexes; use select_related/prefetch_related in Django views "
                    "to eliminate N+1 queries and verify connection pool limits."
                ),
            }
            zh_item = {
                "title": "Django ORM / 数据库查询耗时过高" if is_django else "数据库 SQL 查询占比较高",
                "detail": (
                    f"Worker #{pid}（{thread_name[key]}）在过去 {duration_sec:.0f} 秒内有 "
                    f"{ratio:.1f}% 的时间卡在数据库查询（{loc_zh}）。"
                ),
                "suggestion": (
                    "排查慢 SQL 与缺失索引，Django 视图中使用 select_related/prefetch_related "
                    "消除 N+1 查询并检查连接池上限。"
                ),
            }
            findings.append(
                DiagnosticFinding(
                    id=f"slow-db-{key.replace(':', '-')}",
                    severity="critical" if ratio >= 45.0 else "warning",
                    category="slow_db_io",
                    title=en_item["title"],
                    detail=en_item["detail"],
                    suggestion=en_item["suggestion"],
                    affected_pid=pid,
                    affected_thread=key,
                    ratio_pct=ratio,
                    sample_frame=loc_en,
                    i18n={"en": en_item, "zh": zh_item},
                )
            )

    # Rule 4: Lock Contention
    for key, cnt in thread_lock_counts.most_common(3):
        total = max(1, thread_total[key])
        ratio = (cnt / total) * 100.0
        if ratio >= 15.0:
            pid = thread_pid[key]
            frame = thread_sample_frame[key].get("lock")
            loc_en = _frame_label(frame, "en")
            loc_zh = _frame_label(frame, "zh")
            en_item = {
                "title": "Heavy Thread Lock Contention (Lock/Condition Wait)",
                "detail": (
                    f"Thread {thread_name[key]} in PID #{pid} spent {ratio:.1f}% of samples waiting to acquire locks "
                    f"({loc_en}), severely throttling concurrency."
                ),
                "suggestion": "Shrink lock scope, avoid running I/O or heavy compute while holding locks, or switch to striped/lock-free structures.",
            }
            zh_item = {
                "title": "多线程锁竞争激烈（Lock/Condition 等待）",
                "detail": (
                    f"进程 #{pid} 的线程 {thread_name[key]} 有 {ratio:.1f}% 的采样时间在等待锁释放"
                    f"（{loc_zh}），严重限制并发吞吐。"
                ),
                "suggestion": "缩小锁粒度、避免在持锁期间执行 I/O 或重计算，必要时改用无锁结构或分段锁。",
            }
            findings.append(
                DiagnosticFinding(
                    id=f"lock-contention-{key.replace(':', '-')}",
                    severity="critical" if ratio >= 40.0 else "warning",
                    category="lock_contention",
                    title=en_item["title"],
                    detail=en_item["detail"],
                    suggestion=en_item["suggestion"],
                    affected_pid=pid,
                    affected_thread=key,
                    ratio_pct=ratio,
                    sample_frame=loc_en,
                    i18n={"en": en_item, "zh": zh_item},
                )
            )

    # Rule 5: Slow Network I/O (if not already covered by event loop blocking)
    loop_blocked_threads = {
        f.affected_thread for f in findings if f.category == "event_loop_blocking"
    }
    for key, cnt in thread_net_counts.most_common(2):
        if key in loop_blocked_threads:
            continue
        total = max(1, thread_total[key])
        ratio = (cnt / total) * 100.0
        if ratio >= 20.0:
            pid = thread_pid[key]
            frame = thread_sample_frame[key].get("net")
            loc_en = _frame_label(frame, "en")
            loc_zh = _frame_label(frame, "zh")
            en_item = {
                "title": "Slow External Network I/O",
                "detail": (
                    f"PID #{pid} ({thread_name[key]}) spent {ratio:.1f}% of samples waiting on external HTTP calls or sync sleeps "
                    f"({loc_en})."
                ),
                "suggestion": "Audit downstream API latency, configure explicit connect/read timeouts, and reuse HTTP connection pools.",
            }
            zh_item = {
                "title": "外部网络 I/O 响应缓慢",
                "detail": (
                    f"进程 #{pid}（{thread_name[key]}）有 {ratio:.1f}% 的时间等待外部网络或同步休眠"
                    f"（{loc_zh}）。"
                ),
                "suggestion": "检查下游接口耗时、配置合理连接/读取超时，并复用 HTTP 连接池。",
            }
            findings.append(
                DiagnosticFinding(
                    id=f"slow-net-io-{key.replace(':', '-')}",
                    severity="warning",
                    category="slow_net_io",
                    title=en_item["title"],
                    detail=en_item["detail"],
                    suggestion=en_item["suggestion"],
                    affected_pid=pid,
                    affected_thread=key,
                    ratio_pct=ratio,
                    sample_frame=loc_en,
                    i18n={"en": en_item, "zh": zh_item},
                )
            )

    # Build Top Hotspots list: prioritize user business code first, then direct DB/Net/Lock causes,
    # keeping framework/stdlib frames at the bottom (and excluding pure stdlib/pip clutter when app hotspots exist).
    denom = max(1, total_active_thread_samples)
    hotspots: List[HotspotItem] = []

    def _hotspot_tier(cat_int: int) -> int:
        if cat_int == int(FrameCategory.BUSINESS):
            return 0
        if cat_int in (int(FrameCategory.LOCK), int(FrameCategory.DB_IO), int(FrameCategory.NET_IO)):
            return 1
        if cat_int == int(FrameCategory.FRAMEWORK):
            return 2
        return 3

    has_app_or_cause = any(
        _hotspot_tier(k[3]) <= 1 for k in incl_frame_counts.keys()
    )
    filtered_items = [
        kv for kv in incl_frame_counts.items()
        if not has_app_or_cause or kv[0][3] != int(FrameCategory.STDLIB_THIRDPARTY)
    ]
    ranked = sorted(
        filtered_items,
        key=lambda kv: (_hotspot_tier(kv[0][3]), -kv[1]),
    )
    for idx, ((fname, func, line, cat_int, sub_tag), incl_cnt) in enumerate(ranked[:15]):
        self_cnt = self_frame_counts.get((fname, func, line, cat_int, sub_tag), 0)
        hotspots.append(
            HotspotItem(
                frame_id=idx,
                file=fname,
                func=func,
                line=line,
                category=CATEGORY_LABELS.get(cat_int, "Other"),
                sub_tag=sub_tag or CATEGORY_LABELS.get(cat_int, ""),
                self_samples=self_cnt,
                total_samples=incl_cnt,
                pct=(incl_cnt / denom) * 100.0,
            )
        )

    # Rule 6: CPU Hotspot highlight
    biz_hotspots = [h for h in hotspots if h.category in ("Business Code", "业务代码") and h.pct >= 20.0]
    if biz_hotspots:
        top_biz = biz_hotspots[0]
        short_file = "/".join(top_biz.file.split("/")[-3:])
        en_item = {
            "title": f"Business CPU Hotspot: {top_biz.func}()",
            "detail": (
                f"Function {short_file}:{top_biz.line} ({top_biz.func}) appeared in {top_biz.pct:.1f}% of active stacks, "
                "making it the dominant business CPU path in this window."
            ),
            "suggestion": "Inspect inner loops, algorithmic complexity, or repeated serialization/query calls inside this function.",
        }
        zh_item = {
            "title": f"核心业务热点函数：{top_biz.func}()",
            "detail": (
                f"函数 {short_file}:{top_biz.line} ({top_biz.func}) 出现在 {top_biz.pct:.1f}% 的活跃调用栈中，"
                "是当前采样窗口内耗时最集中的业务执行路径。"
            ),
            "suggestion": "优先审视该函数内部循环、算法复杂度或高频重复序列化/查询逻辑。",
        }
        findings.append(
            DiagnosticFinding(
                id="cpu-business-hotspot",
                severity="warning" if top_biz.pct >= 35.0 else "info",
                category="cpu_hotspot",
                title=en_item["title"],
                detail=en_item["detail"],
                suggestion=en_item["suggestion"],
                ratio_pct=top_biz.pct,
                sample_frame=f"{short_file}:{top_biz.line} in {top_biz.func}",
                i18n={"en": en_item, "zh": zh_item},
            )
        )

    # Determine overall health & write bilingual executive summaries (EN default + ZH)
    has_critical = any(f.severity == "critical" for f in findings)
    has_warning = any(f.severity == "warning" for f in findings)

    if has_critical:
        health_level = "critical"
        top_crit = next(f for f in findings if f.severity == "critical")
        crit_cnt = sum(1 for f in findings if f.severity == "critical")
        sum_en = {
            "summaryHeadline": f"Critical Bottleneck Detected: {top_crit.i18n['en']['title']}",
            "plainSummary": (
                f"Across {duration_sec:.0f}s of non-blocking observation on {framework} ({server_type}), "
                f"pyxray detected {crit_cnt} critical blocking/hotspot alert(s). "
                f"Primary issue: {top_crit.i18n['en']['detail']}"
            ),
        }
        sum_zh = {
            "summaryHeadline": f"发现严重性能瓶颈：{top_crit.i18n['zh']['title']}",
            "plainSummary": (
                f"在过去 {duration_sec:.0f} 秒对 {framework}（{server_type}）的无侵入观测中，"
                f"共发现 {crit_cnt} 项高危阻塞/热点告警。"
                f"首要问题：{top_crit.i18n['zh']['detail']}"
            ),
        }
    elif has_warning:
        health_level = "warning"
        top_warn = next(f for f in findings if f.severity == "warning")
        sum_en = {
            "summaryHeadline": f"Performance Hotspot Requires Attention: {top_warn.i18n['en']['title']}",
            "plainSummary": (
                f"During {duration_sec:.0f}s of monitoring {framework} ({server_type}), the service stayed responsive "
                f"with {len(findings)} advisory finding(s). Prioritize inspecting {top_warn.sample_frame or top_warn.i18n['en']['title']}."
            ),
        }
        sum_zh = {
            "summaryHeadline": f"存在需关注的耗时热点：{top_warn.i18n['zh']['title']}",
            "plainSummary": (
                f"在过去 {duration_sec:.0f} 秒对 {framework}（{server_type}）的观测中，服务可正常响应，"
                f"但检测到 {len(findings)} 项性能瓶颈提示，建议优先优化 {top_warn.sample_frame or top_warn.i18n['zh']['title']}。"
            ),
        }
    else:
        health_level = "healthy"
        sum_en = {
            "summaryHeadline": f"{framework} running smoothly with no stalls or deadlocks",
            "plainSummary": (
                f"Over the past {duration_sec:.0f}s, the process tree and thread pools remained healthy with no event-loop blocking, "
                "deadlocks, or sustained single-thread bottlenecks."
            ),
        }
        sum_zh = {
            "summaryHeadline": f"{framework} 运行平稳，未检测到严重阻塞或卡死",
            "plainSummary": (
                f"过去 {duration_sec:.0f} 秒内进程树与线程池调度正常，未发现事件循环阻塞、死锁或长耗时单点瓶颈。"
            ),
        }
        en_healthy = {
            "title": "Healthy Service Runtime",
            "detail": f"Collected {total_snaps} snapshots; all worker processes and threads remained normally scheduled or idle.",
            "suggestion": "Continue routine sampling or use `pyxray watch` during peak traffic to monitor transient spikes.",
        }
        zh_healthy = {
            "title": "服务运行状态健康",
            "detail": f"共采样 {total_snaps} 帧快照，所有 Worker 进程与线程均处于正常调度或空闲待命状态。",
            "suggestion": "可继续保持常规监控，或在流量高峰期使用 pyxray watch 观察瞬时抖动。",
        }
        findings.append(
            DiagnosticFinding(
                id="healthy-baseline",
                severity="info",
                category="healthy",
                title=en_healthy["title"],
                detail=en_healthy["detail"],
                suggestion=en_healthy["suggestion"],
                ratio_pct=0.0,
                i18n={"en": en_healthy, "zh": zh_healthy},
            )
        )

    # Sort findings by severity
    sev_rank = {"critical": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda f: (sev_rank.get(f.severity, 9), -f.ratio_pct))

    return DiagnosticReport(
        health_level=health_level,
        summary_headline=sum_en["summaryHeadline"],
        plain_summary=sum_en["plainSummary"],
        findings=findings,
        hotspots=hotspots,
        i18n={"en": sum_en, "zh": sum_zh},
    )
