"""Command line interface shared by the local studio and terminal sampler."""

import argparse
import json
import locale
import math
import sys
from pathlib import Path

from pyxray.discovery.service_finder import discover_all_services, resolve_target
from pyxray.report.generator import WARNING, atomic_write, engine_report, redacted, save_payload
from pyxray.sampler.engine import SamplingEngine
from pyxray.sampler.env_check import check_sampling_environment, format_env_diagnostics_text

HOME = Path.home() / ".pyxray"


def language():
    try:
        saved = (HOME / "language").read_text().strip()
        if saved in ("en", "zh"):
            return saved
    except OSError:
        pass
    return "zh" if (locale.getlocale()[0] or "").lower().startswith(("zh", "chinese")) else "en"


def positive(value):
    n = float(value)
    if not math.isfinite(n) or n <= 0:
        raise argparse.ArgumentTypeError("Expected a finite positive number")
    return n


def interval(value):
    n = int(value)
    if not 100 <= n <= 60000:
        raise argparse.ArgumentTypeError("100–60000 ms")
    return n


def build_parser(lang=None):
    zh = (lang or language()) == "zh"
    parser = argparse.ArgumentParser(
        prog="pyxray",
        description="Python 运行诊断与回放" if zh else "Python runtime diagnostics and replay",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name, cn, en in [
        ("serve", "启动本机工作台", "Start the local studio"),
        ("list", "发现 Python 服务", "Discover Python services"),
        ("env-check", "采样环境体检", "Check local capabilities"),
        ("record", "定时录制", "Record a fixed window"),
        ("watch", "实时监控", "Monitor a rolling window"),
    ]:
        p = sub.add_parser(name, help=cn if zh else en)
        p.add_argument(
            "--lang",
            choices=["zh", "en", "auto"],
            help="记住语言偏好" if zh else "Remember language preference",
        )
        if name in ("list", "env-check"):
            p.add_argument("--json", action="store_true")
            continue
        p.add_argument(
            "--source-root",
            action="append",
            default=[],
            metavar="DIR",
            help="允许采集源码的目录，可重复" if zh else "Allow source snapshots under DIR (repeatable)",
        )
        if name == "serve":
            p.add_argument("--port", type=int, default=3000)
            p.add_argument("--reports-dir", type=Path, default=HOME / "reports")
            continue
        group = p.add_mutually_exclusive_group(required=True)
        for flag in ("systemd", "supervisor", "pid", "match"):
            group.add_argument("--" + flag, type=int if flag == "pid" else str)
        p.add_argument("--interval", type=interval, default=500, metavar="MS")
        p.add_argument("--strict-pyspy", action="store_true")
        p.add_argument("--stuck-threshold", type=positive, default=5.0, metavar="SEC")
        mode = p.add_mutually_exclusive_group()
        mode.add_argument(
            "--confirm-sensitive-export", action="store_true", help=WARNING["zh" if zh else "en"]
        )
        mode.add_argument(
            "--redact",
            action="store_true",
            help="移除源码及启动参数" if zh else "Remove sources and command lines",
        )
        if name == "watch":
            p.add_argument("-w", "--window", type=positive, default=60.0, metavar="SEC")
            p.add_argument("--export-dir", type=Path, default=Path.cwd())
            p.add_argument("--max-ticks", type=int)
        else:
            p.add_argument("-d", "--duration", type=positive, default=60.0, metavar="SEC")
            p.add_argument("-o", "--output", default="pyxray_report.html")
            p.add_argument("--json-out")
            p.add_argument("--json-summary", action="store_true")
    return parser


def confirm(args):
    if args.redact:
        return True
    print(WARNING[args.lang], file=sys.stderr)
    if args.confirm_sensitive_export:
        return True
    if not sys.stdin.isatty():
        print("--confirm-sensitive-export / --redact", file=sys.stderr)
        return False
    print(
        "确认导出？ [y/N] " if args.lang == "zh" else "Export? [y/N] ", end="", file=sys.stderr, flush=True
    )
    return sys.stdin.readline().strip().lower() in ("y", "yes")


def main(argv=None):
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang")
    selected = pre.parse_known_args(argv)[0].lang
    args = build_parser(selected).parse_args(argv)
    try:
        if args.lang:
            atomic_write(HOME / "language", args.lang)
        args.lang = language()
        zh = args.lang == "zh"
        if args.command == "serve":
            from pyxray.server import serve

            serve(args)
            return 0
        if args.command == "env-check":
            env = check_sampling_environment()
            print(json.dumps(env.to_dict()) if args.json else format_env_diagnostics_text(env, args.lang))
            return 0
        if args.command == "list":
            services = discover_all_services()
            if args.json:
                print(json.dumps([s.to_dict() for s in services], ensure_ascii=False))
            else:
                print(
                    "来源          主 PID   子进程   框架               服务"
                    if zh
                    else "SOURCE         PID      CHILDREN FRAMEWORK          SERVICE"
                )
                for s in services:
                    print(
                        f"{s.source:<14} {s.main_pid:<8} {s.child_count:<8} {s.framework:<18} {s.service_name}"
                    )
            return 0
        if args.command == "record" and not confirm(args):
            return 2
        target = resolve_target(args.systemd, args.supervisor, args.pid, args.match)
        engine = SamplingEngine(
            target,
            args.window if args.command == "watch" else args.duration + 1,
            args.interval,
            allow_procfs_fallback=not args.strict_pyspy,
            source_roots=args.source_root,
        )
        if args.command == "watch":
            from pyxray.ui.terminal import run_watch_tui

            run_watch_tui(engine, args, confirm)
            return 0
        snaps = engine.record(args.duration)
        data = engine_report(engine, snaps, args.stuck_threshold)
        if args.redact:
            data = redacted(data)
        save_payload(data, args.output, args.json_out)
        if args.json_summary:
            print(
                json.dumps(
                    dict(
                        outputHtml=args.output,
                        outputJson=args.json_out,
                        meta=data["meta"],
                        diagnostics=data["diagnostics"],
                    ),
                    ensure_ascii=False,
                )
            )
        else:
            print(args.output, data["diagnostics"]["i18n"][args.lang]["summaryHeadline"])
            if data["meta"]["quality"]["partial"]:
                print(
                    "部分采样失败" if zh else "Partial stack capture",
                    data["meta"]["quality"],
                    file=sys.stderr,
                )
        return 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError) as exc:
        print("[pyxray]", str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
