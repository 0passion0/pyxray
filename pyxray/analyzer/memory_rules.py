"""Window-only memory analysis. Never re-open an old PID during replay or export."""

from collections import defaultdict

from pyxray.models import DiagnosticFinding


def _total(metrics, key):
    values = [getattr(m, key) for m in metrics]
    return round(sum(values), 2) if values and None not in values else None


def analyze_memory_profile(snapshots, framework, server_type, live_details=None):
    if not snapshots:
        return {}, []
    rows, timeline, consumers, findings = [], [], [], []
    by_pid = defaultdict(list)
    for idx, snap in enumerate(snapshots):
        ms = snap.metrics.values()
        timeline.append(
            dict(
                snapIdx=idx,
                t=snap.timestamp_ms - snapshots[0].timestamp_ms,
                rssMb=_total(ms, "rss_mb"),
                pssMb=_total(ms, "pss_mb"),
                ussMb=_total(ms, "uss_mb"),
                byPid={str(pid): m.rss_mb for pid, m in snap.metrics.items()},
            )
        )
        for pid, m in snap.metrics.items():
            by_pid[pid].append((idx, m))

    for pid, series in by_pid.items():
        first, last = series[0][0], series[-1][0]
        proc = snapshots[last].processes[pid]
        m = series[-1][1]
        rss = [sample.rss_mb for _, sample in series]
        delta = round(rss[-1] - rss[0], 2)
        elapsed = (snapshots[last].timestamp_ms - snapshots[first].timestamp_ms) / 1000
        peak = series[rss.index(max(rss))][0]
        increasing = sum(b >= a - 0.05 for a, b in zip(rss, rss[1:]))
        growth = len(rss) >= 6 and elapsed >= 5 and delta >= 4 and increasing >= 0.75 * (len(rss) - 1)
        pattern = (
            "accumulation"
            if growth
            else "transient_spike"
            if max(rss) - max(rss[0], rss[-1]) >= 5
            else "stable"
        )
        region_idx, regions = next(((i, r.regions) for i, r in reversed(series) if r.regions), (None, ()))
        rows.append(
            dict(
                pid=pid,
                role=proc.role,
                rssMb=m.rss_mb,
                pssMb=m.pss_mb,
                regionIndex=region_idx,
                regions=[list(r) for r in regions],
                ussMb=m.uss_mb,
                sharedMb=m.shared_mb,
                startRssMb=rss[0],
                endRssMb=rss[-1],
                peakRssMb=max(rss),
                peakIndex=peak,
                deltaMb=delta,
                patternCode=pattern,
                growthRateMbPerMin=round(delta * 60 / elapsed, 1) if elapsed else None,
                openFds=m.open_fds,
                tcpConns=m.tcp_conns,
                numThreads=m.num_threads,
            )
        )
        if growth:
            en = dict(
                title="Sustained RSS growth",
                detail=f"PID {pid} gained {delta} MiB in {elapsed:.1f}s. This trend alone does not establish a leak.",
                suggestion="Compare longer windows at similar load. Review caches and object lifetimes.",
            )
            zh = dict(
                title="常驻内存持续增长",
                detail=f"进程 {pid} 在 {elapsed:.1f} 秒内 RSS 增长 {delta} MiB，仅凭该趋势无法确定泄漏。",
                suggestion="比较相近负载下的多个时间段，检查缓存及对象生命周期。",
            )
            findings.append(
                DiagnosticFinding(
                    f"growth-{pid}",
                    "warning",
                    "memory_accumulation",
                    **en,
                    affected_pid=pid,
                    i18n={"en": en, "zh": zh},
                    evidence=dict(start=first, end=last, index=peak, kind="trend"),
                )
            )
            consumers.append(dict(patternCode=pattern, pid=pid, deltaMb=delta))

    end = timeline[-1]
    workers = [
        r
        for r in rows
        if r["role"] == "Worker" and r["ussMb"] is not None and r["pid"] in snapshots[-1].metrics
    ]
    # A large private fraction is a reason to investigate sharing, not a byte count of duplicated data.
    possible = len(workers) > 1 and all(r["ussMb"] > 0.7 * r["rssMb"] for r in workers)
    if possible and end["pssMb"] is not None:
        consumers.append(
            dict(patternCode="duplicate_definition", kind="hypothesis", pids=[w["pid"] for w in workers])
        )
    demo = snapshots[0].demo
    summary = dict(
        totalRssMb=end["rssMb"],
        realPssMb=end["pssMb"],
        totalUssMb=end["ussMb"],
        windowDeltaMb=round(end["rssMb"] - timeline[0]["rssMb"], 2)
        if end["rssMb"] is not None and timeline[0]["rssMb"] is not None
        else None,
        duplicateWasteMb=None,
        dataSource="simulation" if demo else "OS",
        sharingHypothesis=possible and end["pssMb"] is not None,
    )
    return dict(
        summary=summary, processes=rows, timeline=timeline, consumers=consumers, categories=[]
    ), findings
