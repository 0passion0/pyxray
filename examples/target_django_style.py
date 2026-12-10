#!/usr/bin/env python3
"""
Phase 5 Fault-Injection Target 2: Multi-Worker Django / Gunicorn WSGI Style Service.
Runs cleanly on Python 3.11 stdlib with real Master -> Worker multiprocessing,
real SQLite slow unindexed queries (simulating Django ORM slow SQL),
real threading.Lock contention, and a genuine CPU hotspot loop.
"""

from __future__ import annotations

import argparse
import ctypes
import multiprocessing
import os
import signal
import sqlite3
import threading
import time

PR_SET_NAME = 15


def _set_thread_name(name: str) -> None:
    try:
        libc = ctypes.CDLL("libc.so.6")
        libc.prctl(PR_SET_NAME, ctypes.c_char_p(name.encode("utf-8")[:15]), 0, 0, 0)
    except Exception:
        pass


def compute_order_pricing_matrix(stop: threading.Event) -> None:
    """Deliberate CPU hotspot thread."""
    _set_thread_name("WSGI-CPU-Hot")
    while not stop.is_set():
        acc = 0.0
        for i in range(1, 60000):
            acc += (i * 1.13) / ((i % 17) + 1.0)
        time.sleep(0.03)


def export_slow_orders_view(stop: threading.Event) -> None:
    """Deliberate slow SQLite ORM-style query thread."""
    _set_thread_name("WSGI-SQL-ORM")
    conn = sqlite3.connect(":memory:")
    cur = conn.cursor()
    cur.execute("CREATE TABLE orders (id INTEGER, sku TEXT, amount REAL)")
    cur.executemany(
        "INSERT INTO orders VALUES (?, ?, ?)",
        [(i, f"SKU-{i % 120}", float(i % 500) * 1.5) for i in range(1200)],
    )
    conn.commit()
    try:
        while not stop.is_set():
            # Intentionally unindexed heavy self-join query
            cur.execute(
                "SELECT COUNT(*) FROM orders a JOIN orders b ON a.sku = b.sku WHERE a.amount > 100"
            )
            cur.fetchone()
            time.sleep(0.15)
    finally:
        conn.close()


def update_stock_with_lock(lock: threading.Lock, name: str, hold_sec: float, stop: threading.Event) -> None:
    """Deliberate lock contention threads."""
    _set_thread_name(name)
    while not stop.is_set():
        with lock:
            time.sleep(hold_sec)
        time.sleep(0.02)


def idle_pool_worker(stop: threading.Event) -> None:
    _set_thread_name("WSGI-Idle-1")
    stop.wait()


def _run_worker(worker_id: int, duration_sec: float) -> None:
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    stop = threading.Event()
    inventory_lock = threading.Lock()

    threads = [
        threading.Thread(target=export_slow_orders_view, args=(stop,), daemon=True),
        threading.Thread(target=update_stock_with_lock, args=(inventory_lock, "WSGI-Lock-A", 0.9, stop), daemon=True),
        threading.Thread(target=update_stock_with_lock, args=(inventory_lock, "WSGI-Lock-B", 0.9, stop), daemon=True),
        threading.Thread(target=idle_pool_worker, args=(stop,), daemon=True),
    ]
    if worker_id == 1:
        threads.append(threading.Thread(target=compute_order_pricing_matrix, args=(stop,), daemon=True))

    for t in threads:
        t.start()

    if duration_sec > 0:
        time.sleep(duration_sec)
        stop.set()
    else:
        while True:
            time.sleep(1.0)


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-worker Django/WSGI fault-injection target")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--duration", type=float, default=30.0)
    args = parser.parse_args()

    procs = []
    for wid in range(1, args.workers + 1):
        p = multiprocessing.Process(
            target=_run_worker,
            args=(wid, args.duration),
            name=f"gunicorn-worker-{wid}",
        )
        p.start()
        procs.append(p)

    def _shutdown(*_args) -> None:
        for p in procs:
            if p.is_alive():
                p.terminate()
        os._exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    print(
        f"[target_django_style] Master PID={os.getpid()} spawned {len(procs)} WSGI workers: "
        f"{[p.pid for p in procs]}",
        flush=True,
    )

    for p in procs:
        p.join()


if __name__ == "__main__":
    main()
