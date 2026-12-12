"""Derive findings from stack evidence without changing a recorded sample."""

from collections import Counter, defaultdict

from pyxray.models import CATEGORY_LABELS, DiagnosticFinding, DiagnosticReport, HotspotItem
from pyxray.models import FrameCategory as FC
from pyxray.models import ThreadState as TS

# Each rule owns the threshold and the bilingual interpretation of the evidence.
RULES = {
    "event_loop_blocking": (
        8,
        "Possible event loop blockage",
        "疑似事件循环阻塞",
        "Check synchronous calls on the event loop. Move blocking work off the main thread.",
        "检查事件循环中的同步调用，将阻塞工作移出主线程。",
    ),
    "slow_db_io": (
        15,
        "Frequent database frames",
        "数据库调用占比较高",
        "Confirm latency with query plans and slow-query logs.",
        "结合执行计划与慢查询日志确认耗时。",
    ),
    "slow_net_io": (
        20,
        "Frequent network or sleep frames",
        "网络或休眠调用占比较高",
        "Check downstream latency and timeout settings.",
        "检查下游响应时间与超时设置。",
    ),
    "lock_contention": (
        15,
        "Possible lock contention",
        "疑似锁竞争",
        "Inspect lock scope and wait order. Condition waits can also be intentional.",
        "检查持锁范围和等待顺序，注意排除正常的条件等待。",
    ),
    "suspected_stuck": (
        0,
        "Unchanged stack",
        "调用栈长时间未变化",
        "Check for a long operation or expected wait before diagnosing a stall.",
        "检查长耗时操作并排除正常等待，再判断是否卡死。",
    ),
    "cpu_hotspot": (
        20,
        "Frequent active stack",
        "活跃栈热点",
        "Compare self samples and CPU usage. Stack frequency alone does not measure CPU time.",
        "对照函数自身采样数与 CPU 占用，栈频率不能单独代表 CPU 耗时。",
    ),
}


def _runs(hits, snapshots):
    runs = []
    for idx, frame in hits:
        if runs and not snapshots[idx].dropped and idx == runs[-1][1] + 1 and frame == runs[-1][2]:
            runs[-1][1] = idx
        else:
            runs.append([idx, idx, frame])
    return runs


def summarize(findings, has_stacks, hotspots):
    order = {"critical": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda f: (order[f.severity], -f.ratio_pct))
    level = (
        findings[0].severity
        if findings and findings[0].severity != "info"
        else "healthy"
        if has_stacks
        else "unknown"
    )
    titles = {}
    for lang in ("en", "zh"):
        if findings:
            item = findings[0].i18n[lang]
            title, detail = item["title"], item["detail"]
        elif has_stacks:
            title, detail = (
                ("未发现显著异常", "仅适用于本次采样窗口。")
                if lang == "zh"
                else ("No significant findings", "Limited to the sampled window.")
            )
        else:
            title, detail = (
                ("缺少调用栈", "无法判断 Python 运行状态。")
                if lang == "zh"
                else ("Stacks unavailable", "Python execution could not be assessed.")
            )
        titles[lang] = dict(summaryHeadline=title, plainSummary=detail)
    return DiagnosticReport(
        level, titles["en"]["summaryHeadline"], titles["en"]["plainSummary"], findings, hotspots, titles
    )


def analyze_snapshots(snapshots, framework, server_type, stuck_threshold_sec=5.0):
    counts, inclusive, own = Counter(), Counter(), Counter()
    events = defaultdict(list)
    hot_hits = defaultdict(list)
    stacks = {}
    active = 0
    for index, snap in enumerate(snapshots):
        for key, th in snap.threads.items():
            if not th.frames:
                continue
            counts[key] += 1
            if th.state == TS.IDLE:
                continue
            frames = th.frames
            primary = next((f for f in frames if f.category == FC.BUSINESS), frames[0])
            stacks[key] = th
            if th.state == TS.EVENT_LOOP_BLOCKED:
                events[key, "event_loop_blocking"].append((index, primary))
            for cat, rule in [
                (FC.LOCK, "lock_contention"),
                (FC.DB_IO, "slow_db_io"),
                (FC.NET_IO, "slow_net_io"),
            ]:
                if any(f.category == cat for f in frames[:4]):
                    events[key, rule].append((index, primary))
            if th.state != TS.EVENT_LOOP_BLOCKED:
                events[key, "suspected_stuck"].append((index, frames))
            if th.active:
                active += 1
                own[frames[0]] += 1
                for f in dict.fromkeys(frames):
                    inclusive[f] += 1
                    if f.category == FC.BUSINESS and th.state == TS.CPU_RUNNING:
                        hot_hits[key, f].append((index, f))

    hotspots = []
    ranked = sorted(inclusive, key=lambda f: (f.category != FC.BUSINESS, -inclusive[f]))
    for f in ranked[:30]:
        hotspots.append(
            HotspotItem(
                -1,
                f.filename,
                f.function,
                f.line,
                CATEGORY_LABELS[f.category],
                f.sub_tag,
                own[f],
                inclusive[f],
                100 * inclusive[f] / max(1, active),
            )
        )
    for (key, frame), hits in sorted(hot_hits.items(), key=lambda pair: -len(pair[1]))[:1]:
        events[key, "cpu_hotspot"] = hits
    findings = []
    for (key, rule), hits in events.items():
        threshold, en, zh, en_tip, zh_tip = RULES[rule]
        runs = _runs(hits, snapshots)
        stuck = rule == "suspected_stuck"
        if stuck:
            runs = [
                r
                for r in runs
                if snapshots[r[1]].timestamp_ms - snapshots[r[0]].timestamp_ms >= stuck_threshold_sec * 1000
            ]
        if not runs:
            continue
        start, end, frame = max(runs, key=lambda r: r[1] - r[0])
        seconds = (snapshots[end].timestamp_ms - snapshots[start].timestamp_ms) / 1000
        if stuck:
            frame = next((f for f in frame if f.category == FC.BUSINESS), frame[0])
        n = sum(b - a + 1 for a, b, _ in runs)
        total = active if rule == "cpu_hotspot" else counts[key]
        ratio = 100 * n / total
        if ratio < threshold or n < 2:
            continue
        th = stacks[key]
        severity = (
            "critical"
            if rule == "event_loop_blocking"
            or (stuck and seconds >= 1.5 * stuck_threshold_sec)
            or (rule in ("slow_db_io", "lock_contention") and ratio >= 45)
            else "info"
            if rule == "cpu_hotspot" and ratio < 35
            else "warning"
        )
        loc = f"{frame.filename}:{frame.line} · {frame.function}()"
        detail = f"PID {th.pid} · {th.name} · {n}/{total} ({ratio:.1f}%) · {loc}"
        if stuck:
            detail += f" · {seconds:.1f}s"
        languages = {
            "en": dict(title=en, detail=detail, suggestion=en_tip),
            "zh": dict(title=zh, detail=detail, suggestion=zh_tip),
        }
        findings.append(
            DiagnosticFinding(
                f"{rule}-{key}",
                severity,
                rule,
                en,
                detail,
                en_tip,
                th.pid,
                key,
                ratio,
                loc,
                evidence=dict(
                    index=start,
                    start=start,
                    end=end,
                    intervals=[[a, b] for a, b, _ in runs],
                    frame=[frame.filename, frame.function, frame.line],
                    kind="stack",
                    count=n,
                    total=total,
                ),
                i18n=languages,
            )
        )
    return summarize(findings, bool(counts), hotspots)
