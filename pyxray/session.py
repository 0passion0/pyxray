"""The producer never waits for exports or slow browser clients."""

import threading
import time
import uuid

from pyxray.report.generator import engine_report, redacted
from pyxray.sampler.engine import TargetExited


class Session:
    def __init__(self, engine, library):
        self.id = uuid.uuid4().hex
        self.engine = engine
        self.library = library
        self.done = threading.Event()
        self.wake = threading.Event()
        self.lock = threading.Lock()
        self.view_lock = threading.Lock()
        self.cached = None
        self.error = None
        self.report = None
        self.recording = None
        self.saving = False
        self.thread = threading.Thread(target=self.run, daemon=True)

    def status(self):
        with self.lock:
            rec = self.recording
            return dict(
                id=self.id,
                pid=self.engine.target.main_pid,
                running=not self.done.is_set(),
                error=self.error,
                reportId=self.report,
                saving=self.saving,
                remaining=max(0, round(rec["end"] - time.perf_counter(), 1)) if rec else None,
            )

    def start_record(self, duration, redact):
        with self.lock:
            if self.done.is_set() or self.recording or self.saving:
                raise RuntimeError("busy")
            start = time.perf_counter()
            self.report = None
            self.recording = dict(start=start, end=start + duration, snaps=[], redact=redact)
            self.wake.set()

    def finish_record(self, expected=None):
        with self.lock:
            rec = self.recording
            if not rec or (expected is not None and expected is not rec):
                return
            self.recording = None
            self.saving = True
        try:
            if rec["snaps"]:
                self.report = self.save(rec["redact"], rec["snaps"])
            else:
                self.error = "empty"
        except Exception:
            self.error = "save_failed"
        finally:
            self.saving = False

    def save(self, redact, snaps=None):
        snaps = self.engine.ring_buffer.snapshot_copy() if snaps is None else snaps
        if not snaps:
            raise RuntimeError("empty")
        data = engine_report(self.engine, snaps)
        return self.library.save(redacted(data) if redact else data)

    def view(self):
        with self.view_lock:
            snaps = self.engine.ring_buffer.snapshot_copy()
            if not snaps:
                return None
            if not self.cached or self.cached["meta"]["endTimeMs"] != snaps[-1].timestamp_ms:
                self.cached = engine_report(self.engine, snaps)
            return self.cached

    def run(self):
        try:
            next_tick = time.perf_counter()
            while not self.done.is_set():
                with self.lock:
                    self.wake.clear()
                    rec = self.recording
                    if self.done.is_set():
                        break
                now = time.perf_counter()
                if rec and now >= rec["end"]:
                    threading.Thread(target=self.finish_record, args=(rec,), daemon=True).start()
                    rec = None
                # A new capture starts with a sample even when its duration is
                # shorter than the regular interval. A wakeup only reschedules.
                deadline = min(next_tick, rec["end"]) if rec else next_tick
                if rec and not rec["snaps"]:
                    deadline = now
                if deadline > now:
                    self.wake.wait(deadline - now)
                    continue
                start = time.perf_counter()
                snap = self.engine.sample_once()
                with self.lock:
                    rec = self.recording
                    if rec and rec["start"] <= start < rec["end"]:
                        rec["snaps"].append(snap)
                next_tick = start + self.engine.interval_ms / 1000
        except TargetExited:
            self.error = "exited"
        except Exception:
            self.error = "sampling_failed"
        finally:
            self.done.set()
            self.finish_record()
            self.engine.close()

    def stop(self):
        self.done.set()
        self.wake.set()
        self.thread.join()
        while self.saving:
            time.sleep(0.03)


def update(previous, current):
    """Full sync on connect, on dictionary changes, or if the reader fell behind."""
    if (
        previous
        and current
        and previous["frames"] == current["frames"]
        and previous["strings"] == current["strings"]
    ):
        last = previous["meta"]["endTimeMs"]
        for i, s in enumerate(current["snapshots"]):
            if s["ts"] == last:
                delta = {
                    k: v
                    for k, v in current.items()
                    if k not in {"snapshots", "frames", "strings", "sources"}
                }
                delta["snapshots"] = current["snapshots"][i + 1 :]
                delta["sources"] = {
                    k: v for k, v in current["sources"].items() if k not in previous["sources"]
                }
                return dict(delta=delta, sourceKeys=list(current["sources"]))
    return dict(full=current)
