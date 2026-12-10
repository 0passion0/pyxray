"""Shared i18n catalog loader for pyxray reports and CLI."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
from typing import Any, Dict


@lru_cache(maxsize=1)
def load_catalog() -> Dict[str, Any]:
    """Load the shared bilingual translation catalog."""
    catalog_path = Path(__file__).resolve().parent / "catalog.json"
    with catalog_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def catalog_json_for_html() -> str:
    """Serialize the shared catalog safely for embedding in standalone HTML."""
    raw = json.dumps(load_catalog(), ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
