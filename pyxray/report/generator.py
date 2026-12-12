"""Encode captured evidence, including source versions, without touching the target."""

import copy
import html
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from pyxray.analyzer.memory_rules import analyze_memory_profile
from pyxray.analyzer.rules import analyze_snapshots, summarize
from pyxray.models import build_compact_payload

STATIC = Path(__file__).resolve().parents[1] / "static"
WARNING = {
    "zh": "完整报告可能包含业务源码、主机名、路径、启动密码、令牌及密钥。仅限可信内部使用。",
    "en": "Full reports may include source files, hostnames, paths, passwords, tokens and keys in startup arguments. Trusted internal use only.",
}


def _safe_json_for_script(data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return raw.translate({ord(c): f"\\u{ord(c):04x}" for c in "<>&\u2028\u2029"})


def serialize_report_json(
    snapshots,
    service_name,
    discovery_mode,
    framework,
    server_type,
    sample_interval_ms,
    sampler_backend,
    stuck_threshold_sec=5.0,
):
    diag = analyze_snapshots(snapshots, framework, server_type, stuck_threshold_sec)
    memory, extra = analyze_memory_profile(snapshots, framework, server_type)
    if extra:
        diag = summarize(
            diag.findings + extra,
            any(t.frames for s in snapshots for t in s.threads.values()),
            diag.hotspots,
        )
    data = build_compact_payload(
        snapshots,
        diag,
        service_name,
        discovery_mode,
        framework,
        server_type,
        sample_interval_ms,
        sampler_backend,
        memory_profile=memory,
    )
    frame_lookup = {
        (data["strings"][a], data["strings"][b], line): idx
        for idx, (a, b, line, *_) in enumerate(data["frames"])
    }
    for item in data["diagnostics"]["findings"]:
        evidence = item["evidence"]
        if "frame" in evidence:
            evidence["frameId"] = frame_lookup[tuple(evidence.pop("frame"))]
    if data["meta"]["demo"]:
        data["meta"].update(
            hostname="demo", platform="demo", samplerBackend="simulation", pythonVersion="simulated"
        )
    return data


def engine_report(engine, snaps=None, threshold=5.0):
    t = engine.target
    return serialize_report_json(
        engine.ring_buffer.snapshot_copy() if snaps is None else snaps,
        t.service_name,
        t.discovery_mode,
        t.framework,
        t.server_type,
        engine.interval_ms,
        engine.backend_label,
        threshold,
    )


def redacted(data):
    """Remove entire source and argument fields, including legacy copies in memory rows."""
    result = copy.deepcopy(data)
    result["sources"] = {}
    result["meta"].update(hostname="[hidden]", serviceName="Python", redacted=True)
    for snap in result["snapshots"]:
        snap.pop("sources", None)
    for proc in [*result["processes"], *(result.get("memory") or {}).get("processes", [])]:
        proc["cmdline"] = "[hidden]"
        proc.pop("argv", None)
    return result


def render_page(payload=None, token=""):
    offline = payload is not None
    title = html.escape(str(payload["meta"]["serviceName"])) + " · pyxray" if offline else "pyxray"
    if offline:
        css = (STATIC / "studio.css").read_text("utf-8")
        js = (STATIC / "studio.js").read_text("utf-8").replace("</script", r"<\/script")
        style = f"<style>{css}</style>"
        script = f'<script id="pyxray-data" type="application/json">{_safe_json_for_script(payload)}</script><script>{js}</script>'
        policy = "default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    else:
        style = '<link rel="stylesheet" href="/studio.css">'
        script = '<script src="/studio.js"></script>'
        policy = "default-src 'self'; connect-src 'self' ws://127.0.0.1:* ws://localhost:*; img-src 'self' data:; style-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{policy}">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="session" content="{token}"><link rel="icon" href="data:,"><title>{title}</title>{style}</head>
<body><div id="root"></div>{script}</body></html>"""


def render_html_from_payload(payload):
    return render_page(payload)


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as file:
        tmp = Path(file.name)
    try:
        tmp.write_text(text, encoding="utf-8", newline="\n")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def save_payload(payload, output_path, json_output_path=None):
    if json_output_path and Path(output_path).resolve() == Path(json_output_path).resolve():
        raise ValueError("Choose different HTML and JSON paths")
    atomic_write(output_path, render_html_from_payload(payload))
    if json_output_path:
        atomic_write(json_output_path, _safe_json_for_script(payload))


def generate_html_report(
    snapshots,
    output_path,
    service_name,
    discovery_mode,
    framework,
    server_type,
    sample_interval_ms=500,
    sampler_backend="py-spy",
    stuck_threshold_sec=5.0,
    json_output_path=None,
):
    payload = serialize_report_json(
        snapshots,
        service_name,
        discovery_mode,
        framework,
        server_type,
        sample_interval_ms,
        sampler_backend,
        stuck_threshold_sec,
    )
    save_payload(payload, output_path, json_output_path)
    return payload
