"""Private report library. Only JSON is persisted. HTML always uses trusted assets."""

import json
import math
import re
import threading
import uuid
from functools import lru_cache
from pathlib import Path

from pyxray.report.generator import atomic_write, serialize_report_json

DEMOS = ("fastapi_event_loop_demo", "django_orm_lock_demo")


@lru_cache(maxsize=2)
def demo(key):
    from pyxray.demo_presets import build_django_60s_snapshots, build_fastapi_60s_snapshots

    if key == DEMOS[0]:
        build, fw, server, name = (
            build_fastapi_60s_snapshots,
            "FastAPI / ASGI",
            "uvicorn",
            "orders-fastapi.service",
        )
    else:
        build, fw, server, name = (
            build_django_60s_snapshots,
            "Django / WSGI",
            "gunicorn",
            "ecommerce_django",
        )
    return serialize_report_json(build(1700000000000), name, "demo", fw, server, 500, "simulation")


def _check(value):
    if not value:
        raise ValueError("invalid_report")


def _fields(obj, fields, kind=str):
    _check(isinstance(obj, dict) and all(isinstance(obj[name], kind) for name in fields.split()))


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _validate_diagnostics(diag, frames, snaps, legacy):
    _fields(diag, "healthLevel summaryHeadline plainSummary")
    _fields(diag, "hotspots findings", list)
    for h in diag["hotspots"]:
        _fields(h, "file func category")
        _check(all(_number(h[k]) for k in ("line", "pct", "totalSamples", "selfSamples")))
        expected = frames.get((h["file"], h["func"], h["line"]))
        if legacy:
            h["frameId"] = expected
        else:
            _check(expected is not None and h["frameId"] == expected)
    for f in diag["findings"]:
        _fields(f, "id title detail severity category suggestion")
        _check(f.get("affectedPid") is None or type(f["affectedPid"]) is int)
        _check(f.get("affectedThread") is None or isinstance(f["affectedThread"], str))
        if not (ev := f.get("evidence")):
            continue
        for name in ("start", "end", "index"):
            _check(type(ev[name]) is int and 0 <= ev[name] < len(snaps))
        _check(ev["start"] <= ev["index"] <= ev["end"])
        for a, b in ev.get("intervals", []):
            _check(type(a) is int and type(b) is int and 0 <= a <= b < len(snaps))
        if "frameId" in ev:
            _check(ev["frameId"] in snaps[ev["index"]]["th"][f["affectedThread"]][1])


def validate(data):
    """Validate references before storing imported JSON. Never dereference source paths."""
    try:
        _check(data["schemaVersion"] in ("1.0", "2.0"))
        legacy = data["schemaVersion"] == "1.0"
        _fields(data, "strings frames snapshots threads processes", list)
        _fields(data["meta"], "serviceName hostname framework samplerBackend")
        if not legacy:
            _fields(data["meta"], "platform")
            _fields(data["meta"]["quality"], "partial dropped stackSamples", int)
        _check(all(_number(data["meta"][k]) for k in ("startTimeMs", "durationSec", "sampleIntervalMs")))
        strings = data["strings"]
        _check(all(isinstance(s, str) for s in strings))
        snaps = data["snapshots"]
        _check(snaps and data["meta"]["sampleIntervalMs"] > 0)
        sources = data.setdefault("sources", {})
        _check(
            isinstance(sources, dict)
            and all(isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", k) for k, v in sources.items())
        )
        frames = {}
        for i, (a, b, line, cat, c) in enumerate(data["frames"]):
            _check(
                all(type(x) is int for x in (a, b, line, cat, c))
                and min(a, b, c) >= 0
                and max(a, b, c) < len(strings)
            )
            frames[strings[a], strings[b], line] = i
        pids = set()
        for p in data["processes"]:
            _fields(p, "name role cmdline")
            _check(type(p["pid"]) is int)
            pids.add(str(p["pid"]))
        keys = set()
        for t in data["threads"]:
            _fields(t, "name key")
            _check(str(t["pid"]) in pids and type(t["tid"]) is int and t["key"] == f"{t['pid']}:{t['tid']}")
            keys.add(t["key"])
        prev = -1
        for s in snaps:
            _check(_number(s["t"]) and s["t"] >= prev and _number(s["ts"]))
            prev = s["t"]
            for pid, row in s["p"].items():
                _check(pid in pids and isinstance(row, list) and len(row) >= 6 and isinstance(row[5], str))
                _check(
                    all(_number(x) for x in row[1:3])
                    and all(x is None or _number(x) for x in row[:1] + row[3:5] + row[6:])
                )
            for key, (state, ids, category) in s["th"].items():
                _check(
                    key in keys and isinstance(ids, list) and type(state) is int and type(category) is int
                )
                _check(all(type(i) is int and 0 <= i < len(data["frames"]) for i in ids))
            _check(all(k in sources for k in s.get("sources", {}).values()))
            if s.get("quality") is not None:
                _fields(s["quality"], "errors", list)
                _check(all(isinstance(msg, str) for msg in s["quality"]["errors"]))
                _check(_number(s["quality"]["elapsedMs"]))
        _validate_diagnostics(data["diagnostics"], frames, snaps, legacy)
        if mem := data.get("memory"):
            _fields(mem, "timeline processes", list)
            _check(isinstance(mem["summary"], dict))
            for point in mem["timeline"]:
                _check(all(point.get(k) is None or _number(point[k]) for k in ("rssMb", "pssMb", "ussMb")))
            for row in mem["processes"]:
                _check(type(row["pid"]) is int and str(row["pid"]) in pids)
                for key in ("peakIndex", "regionIndex"):
                    _check(row.get(key) is None or (type(row[key]) is int and 0 <= row[key] < len(snaps)))
                _check(_number(row["deltaMb"]) and _number(row["peakRssMb"]))
                for name, category, pss, rss in row.get("regions", []):
                    _check(
                        isinstance(name, str)
                        and isinstance(category, str)
                        and _number(pss)
                        and _number(rss)
                    )
        return data
    except (TypeError, KeyError, IndexError, AttributeError, ValueError, OverflowError) as exc:
        raise ValueError("invalid_report") from exc


class Library:
    def __init__(self, folder):
        self.folder = Path(folder).expanduser().resolve()
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._cache = {}
        self._lock = threading.Lock()

    def _path(self, key):
        if not re.fullmatch(r"capture_[a-f0-9]{32}", key):
            raise FileNotFoundError
        p = self.folder / (key + ".json")
        if p.resolve() != p or p.is_symlink():
            raise FileNotFoundError
        return p

    def read(self, key):
        if key in DEMOS:
            return demo(key)
        return validate(json.loads(self._path(key).read_text("utf-8")))

    def save(self, data):
        key = "capture_" + uuid.uuid4().hex
        atomic_write(
            self._path(key), json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        )
        return key

    def delete(self, key):
        self._path(key).unlink()
        with self._lock:
            self._cache.pop(key, None)

    def list(self):
        rows = []
        with self._lock:
            for file in self.folder.glob("capture_*.json"):
                key = file.stem
                try:
                    stat = self._path(key).stat()
                    stamp = (stat.st_mtime_ns, stat.st_size)
                    if key not in self._cache or self._cache[key][0] != stamp:
                        data = self.read(key)
                        row = dict(
                            id=key,
                            meta=data["meta"],
                            health=data["diagnostics"]["healthLevel"],
                            size=stat.st_size,
                            mtime=stat.st_mtime * 1000,
                        )
                        self._cache[key] = (stamp, row)
                    rows.append(self._cache[key][1])
                except (OSError, ValueError, KeyError, RecursionError):
                    continue
        return sorted(rows, key=lambda r: -r["mtime"])
