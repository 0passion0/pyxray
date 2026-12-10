"""Report generator that compresses snapshots and writes a single-file interactive HTML report."""

from __future__ import annotations

import html
import json
import os
from typing import Any, Dict, List, Optional

from pyxray.analyzer.memory_rules import analyze_memory_profile
from pyxray.analyzer.rules import analyze_snapshots
from pyxray.i18n import catalog_json_for_html
from pyxray.models import Snapshot, build_compact_payload
from pyxray.report.template import HTML_REPORT_TEMPLATE


def _safe_json_for_script(payload: Dict[str, Any]) -> str:
    """Serialize JSON safely for inline <script> tags, neutralizing </script> and line separators."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def serialize_report_json(
    snapshots: List[Snapshot],
    service_name: str,
    discovery_mode: str,
    framework: str,
    server_type: str,
    sample_interval_ms: int,
    sampler_backend: str,
    stuck_threshold_sec: float = 5.0,
) -> Dict[str, Any]:
    """Run diagnostic + memory forensics analysis and encode snapshots into the compact interned payload."""
    diag = analyze_snapshots(
        snapshots=snapshots,
        framework=framework,
        server_type=server_type,
        stuck_threshold_sec=stuck_threshold_sec,
    )
    mem_profile, mem_findings = analyze_memory_profile(
        snapshots=snapshots,
        framework=framework,
        server_type=server_type,
    )
    if mem_findings:
        # Remove healthy baseline card if real memory alerts exist
        diag.findings = [f for f in diag.findings if f.category != "healthy"] + mem_findings
        sev_rank = {"critical": 0, "warning": 1, "info": 2}
        diag.findings.sort(key=lambda f: (sev_rank.get(f.severity, 9), -f.ratio_pct))
        if any(f.severity == "critical" for f in diag.findings):
            diag.health_level = "critical"
        elif any(f.severity == "warning" for f in diag.findings) and diag.health_level == "healthy":
            diag.health_level = "warning"

    return build_compact_payload(
        snapshots=snapshots,
        diagnostics=diag,
        service_name=service_name,
        discovery_mode=discovery_mode,
        framework=framework,
        server_type=server_type,
        sample_interval_ms=sample_interval_ms,
        sampler_backend=sampler_backend,
        memory_profile=mem_profile,
    )


def render_html_from_payload(payload: Dict[str, Any]) -> str:
    """Inject a compact report payload & shared i18n catalog into the zero-CDN standalone HTML template."""
    title = html.escape(str(payload.get("meta", {}).get("serviceName", "Python Service")))
    safe_json = _safe_json_for_script(payload)
    return (
        HTML_REPORT_TEMPLATE.replace("__TITLE__", title)
        .replace("__I18N_JSON__", catalog_json_for_html())
        .replace("__PAYLOAD_JSON__", safe_json)
    )


def generate_html_report(
    snapshots: List[Snapshot],
    output_path: str,
    service_name: str,
    discovery_mode: str,
    framework: str,
    server_type: str,
    sample_interval_ms: int = 500,
    sampler_backend: str = "py-spy --nonblocking --idle --subprocesses",
    stuck_threshold_sec: float = 5.0,
    json_output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate the standalone single-file interactive HTML report and write it atomically."""
    payload = serialize_report_json(
        snapshots=snapshots,
        service_name=service_name,
        discovery_mode=discovery_mode,
        framework=framework,
        server_type=server_type,
        sample_interval_ms=sample_interval_ms,
        sampler_backend=sampler_backend,
        stuck_threshold_sec=stuck_threshold_sec,
    )
    html_content = render_html_from_payload(payload)

    out_dir = os.path.dirname(os.path.abspath(output_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    tmp_path = f"{output_path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(html_content)
    os.replace(tmp_path, output_path)

    if json_output_path:
        j_dir = os.path.dirname(os.path.abspath(json_output_path))
        if j_dir:
            os.makedirs(j_dir, exist_ok=True)
        with open(json_output_path, "w", encoding="utf-8") as jf:
            json.dump(payload, jf, ensure_ascii=False, separators=(",", ":"))

    return payload
