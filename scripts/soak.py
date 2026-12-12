"""Real single-process soak test. No user processes or command lines are recorded."""

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def workload():
    while True:
        time.sleep(0.05)


def soak(duration):
    import psutil

    from pyxray.discovery.service_finder import resolve_target
    from pyxray.report.generator import engine_report, save_payload
    from pyxray.report.library import validate
    from pyxray.sampler.engine import SamplingEngine

    child = subprocess.Popen([sys._base_executable, str(Path(__file__).resolve()), "child"])
    try:
        time.sleep(0.5)
        sampler = SamplingEngine(
            resolve_target(pid=child.pid), source_roots=[Path(__file__).parent], allow_procfs_fallback=False
        )
        start = time.monotonic()
        report_at = 0
        count = 0
        rss = []
        dropped = 0
        while time.monotonic() - start < duration:
            tick = time.monotonic()
            sample = sampler.sample_once()
            count += 1
            dropped += sample.dropped
            assert sample.sources and any(t.frames for t in sample.threads.values())
            if tick - start >= report_at or tick - start >= duration - 0.51:
                window = sampler.ring_buffer.snapshot_copy()
                assert window[-1].timestamp_ms - window[0].timestamp_ms <= 60000
                assert len(window) <= 121
                payload = engine_report(sampler, window)
                with tempfile.TemporaryDirectory() as folder:
                    html, raw = Path(folder) / "capture.html", Path(folder) / "capture.json"
                    save_payload(payload, html, raw)
                    assert validate(json.loads(raw.read_text(encoding="utf8")))["sources"]
                    assert 'id="pyxray-data"' in html.read_text(encoding="utf8")
                rss.append(round(psutil.Process().memory_info().rss / 1048576, 2))
                print(
                    round(tick - start),
                    "s",
                    count,
                    "ticks",
                    len(window),
                    "kept",
                    rss[-1],
                    "MiB",
                    dropped,
                    "missed",
                    flush=True,
                )
                report_at += 60
            time.sleep(max(0, tick + 0.5 - time.monotonic()))
        sampler.close()
        assert child.poll() is None
        if len(rss) > 5:
            assert rss[-1] < rss[3] + 20, rss
    finally:
        if child.poll() is None:
            child.terminate()
        child.wait(timeout=10)


if __name__ == "__main__":
    if sys.argv[1:] == ["child"]:
        workload()
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        soak(float(sys.argv[1]) if len(sys.argv) > 1 else 1800)
