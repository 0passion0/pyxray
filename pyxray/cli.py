"""Unified command-line entry point for pyxray (`list`, `watch`, `record`, `env-check`)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import List, Optional

from pyxray.discovery.service_finder import discover_all_services, resolve_target
from pyxray.report.generator import generate_html_report
from pyxray.sampler.engine import SamplingEngine
from pyxray.sampler.env_check import check_sampling_environment, format_env_diagnostics_text
from pyxray.ui.terminal import run_watch_tui


def _cmd_list(as_json: bool, lang: str = "zh") -> int:
    services = discover_all_services()
    if as_json:
        print(json.dumps([s.to_dict() for s in services], ensure_ascii=False, indent=2))
        return 0

    if not services:
        print(
            "No active Python services detected (systemd / supervisor / standalone)."
            if lang == "en"
            else "当前未发现正在运行的 Python 服务（systemd / supervisor / 独立进程）。"
        )
        return 0

    header = (
        f"{'SOURCE':<12} {'SERVICE':<28} {'MAIN PID':<9} {'WORKERS':<7} {'FRAMEWORK':<18} {'CMDLINE'}"
        if lang == "en"
        else f"{'来源':<12} {'服务名':<28} {'主 PID':<9} {'子进程':<7} {'框架类型':<18} {'启动命令'}"
    )
    print(header)
    print("-" * 110)
    for svc in services:
        cmd_short = svc.cmdline if len(svc.cmdline) <= 44 else svc.cmdline[:41] + "..."
        print(
            f"{svc.source:<12} {svc.service_name:<28} {svc.main_pid:<9} {svc.child_count:<7} {svc.framework:<18} {cmd_short}"
        )
    return 0


def _cmd_env_check(as_json: bool, lang: str = "zh") -> int:
    res = check_sampling_environment()
    if as_json:
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(format_env_diagnostics_text(res, lang=lang))
    return 0


def _cmd_record(args: argparse.Namespace) -> int:
    env = check_sampling_environment()
    if not env.ready_for_pyspy and not args.json_summary:
        print(format_env_diagnostics_text(env), file=sys.stderr)
        print("-> 已启用非侵入 Linux /proc 观测兜底继续采样（不暂停目标进程）。", file=sys.stderr)

    target = resolve_target(
        systemd=args.systemd,
        supervisor=args.supervisor,
        pid=args.pid,
        match=args.match,
    )

    engine = SamplingEngine(
        target=target,
        window_sec=max(float(args.duration) + 5.0, 60.0),
        interval_ms=args.interval,
        allow_procfs_fallback=not args.strict_pyspy,
    )

    if not args.json_summary:
        print(
            f"[pyxray] 已定位服务 {target.service_name} ({target.framework}, Master PID={target.main_pid}, "
            f"共 {len(target.processes)} 个进程)，开始无侵入采样 {args.duration}s ...",
            file=sys.stderr,
        )

    snapshots = engine.record(duration_sec=float(args.duration))
    payload = generate_html_report(
        snapshots=snapshots,
        output_path=args.output,
        service_name=target.service_name,
        discovery_mode=target.discovery_mode,
        framework=target.framework,
        server_type=target.server_type,
        sample_interval_ms=args.interval,
        sampler_backend=engine.backend_label,
        stuck_threshold_sec=args.stuck_threshold,
        json_output_path=args.json_out,
    )

    if args.json_summary:
        print(
            json.dumps(
                {
                    "outputHtml": args.output,
                    "outputJson": args.json_out,
                    "meta": payload["meta"],
                    "diagnostics": payload["diagnostics"],
                },
                ensure_ascii=False,
            )
        )
    else:
        diag = payload["diagnostics"]
        print(f"[pyxray] 采样完成！共 {len(snapshots)} 帧快照，已生成单文件交互式报告：{args.output}")
        print(f"[pyxray] 体检结论 ({diag['healthLevel']}): {diag['summaryHeadline']}")
    return 0


def _cmd_watch(args: argparse.Namespace) -> int:
    env = check_sampling_environment()
    if not env.ready_for_pyspy:
        print(format_env_diagnostics_text(env), file=sys.stderr)

    target = resolve_target(
        systemd=args.systemd,
        supervisor=args.supervisor,
        pid=args.pid,
        match=args.match,
    )
    engine = SamplingEngine(
        target=target,
        window_sec=float(args.window),
        interval_ms=args.interval,
        allow_procfs_fallback=not args.strict_pyspy,
    )
    run_watch_tui(engine, export_dir=args.export_dir, max_ticks=args.max_ticks)
    return 0


def _add_target_flags(parser: argparse.ArgumentParser) -> None:
    grp = parser.add_mutually_exclusive_group(required=True)
    grp.add_argument("--systemd", type=str, help="通过 systemd 服务名自动定位完整进程树")
    grp.add_argument("--supervisor", type=str, help="通过 supervisor 程序名或进程组 (如 myapi:*) 定位")
    grp.add_argument("--pid", type=int, help="按主进程 PID 采样（自动包含其子进程）")
    grp.add_argument("--match", type=str, help="按命令行关键字匹配目标 Python 进程树")
    parser.add_argument("--interval", type=int, default=500, help="采样间隔（毫秒），默认 500ms")
    parser.add_argument("--strict-pyspy", action="store_true", help="严格要求 py-spy，不降级到 /proc")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pyxray",
        description="pyxray — 无侵入 Python / Django / FastAPI 实时运行诊断与回放工具",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="自动扫描本机运行的 systemd / supervisor / 独立 Python 服务")
    p_list.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 格式输出")
    p_list.add_argument("--lang", choices=["en", "zh"], default="zh", help="Output language (en / zh)")

    p_env = sub.add_parser("env-check", help="检查 py-spy、CAP_SYS_PTRACE 权限与依赖环境")
    p_env.add_argument("--json", action="store_true", dest="as_json", help="以 JSON 格式输出")
    p_env.add_argument("--lang", choices=["en", "zh"], default="zh", help="Output language (en / zh)")

    p_rec = sub.add_parser("record", help="定向无侵入采样指定时长并导出单文件交互式 HTML 报告")
    _add_target_flags(p_rec)
    p_rec.add_argument("-d", "--duration", type=float, default=60.0, help="采样时长（秒），默认 60s")
    p_rec.add_argument("-o", "--output", type=str, default="pyxray_report.html", help="输出 HTML 文件路径")
    p_rec.add_argument("--json-out", type=str, default=None, help="可选同时输出压缩 JSON 数据路径")
    p_rec.add_argument("--stuck-threshold", type=float, default=5.0, help="疑似卡死线程判定阈值（秒）")
    p_rec.add_argument("--json-summary", action="store_true", help="向 stdout 输出结构化摘要 JSON")

    p_watch = sub.add_parser("watch", help="实时监控最近 N 秒环形缓冲区，按 e 一键后台导出 HTML")
    _add_target_flags(p_watch)
    p_watch.add_argument("-w", "--window", type=float, default=60.0, help="滑动时间窗（秒），默认 60s")
    p_watch.add_argument("--export-dir", type=str, default=".", help="按 e 导出报告的目录")
    p_watch.add_argument("--max-ticks", type=int, default=None, help="可选最大采样帧数（用于自动化测试）")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            return _cmd_list(args.as_json, lang=args.lang)
        if args.command == "env-check":
            return _cmd_env_check(args.as_json, lang=args.lang)
        if args.command == "record":
            return _cmd_record(args)
        if args.command == "watch":
            return _cmd_watch(args)
        parser.print_help()
        return 1
    except Exception as exc:
        print(f"[pyxray 错误] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
