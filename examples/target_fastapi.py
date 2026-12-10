#!/usr/bin/env python3
"""
Phase 5 Fault-Injection Target 1: Multi-Worker FastAPI / ASGI Style Service.
Runs cleanly on Python 3.11 stdlib (zero external DB/package required) with real
Master -> Worker multiprocessing, real asyncio event loops, ThreadPoolExecutor workers,
and an intentional synchronous blocking call inside the asyncio event loop.
"""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import multiprocessing
import os
import signal
import time
from concurrent.futures import ThreadPoolExecutor

PR_SET_NAME = 15


def _set_thread_name(name: str) -> None:
    try:
        libc = ctypes.CDLL("libc.so.6")
        libc.prctl(PR_SET_NAME, ctypes.c_char_p(name.encode("utf-8")[:15]), 0, 0, 0)
    except Exception:
        pass


def serialize_order_batch(n: int = 8000) -> int:
    """Simulates Pydantic/AnyIO background threadpool work."""
    total = 0
    for i in range(n):
        total += (i * 31) % 97
    return total


def sync_block_erp_lookup(duration: float = 1.6) -> str:
    """Deliberate anti-pattern: synchronous blocking sleep + CPU directly inside asyncio event loop!"""
    end = time.monotonic() + duration
    acc = 0
    while time.monotonic() < end:
        for i in range(120000):
            acc += (i * i) % 97
        time.sleep(0.015)
    return f"erp_ok_{acc % 100}"


async def async_fast_endpoint() -> str:
    """Healthy non-blocking coroutine."""
    await asyncio.sleep(0.05)
    return "fast_ok"


async def _worker_loop(worker_id: int, duration_sec: float, port: int) -> None:
    loop = asyncio.get_running_loop()
    pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="AnyIO-Pool")

    # Warm up thread pool names
    def _tag_worker(idx: int) -> None:
        _set_thread_name(f"AnyIO-Worker-{idx}")
        time.sleep(0.05)

    for idx in range(1, 3):
        loop.run_in_executor(pool, _tag_worker, idx)

    # Start lightweight local ASGI-like TCP HTTP server on worker 1
    server = None
    if worker_id == 1 and port > 0:
        async def handle_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                raw = await asyncio.wait_for(reader.read(512), timeout=1.0)
                req_line = raw.decode("utf-8", errors="ignore").splitlines()[0] if raw else ""
                if "/sync-block" in req_line:
                    body = sync_block_erp_lookup(0.8)
                else:
                    body = await async_fast_endpoint()
                resp = f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\n\r\n{body}"
                writer.write(resp.encode("utf-8"))
                await writer.drain()
            except Exception:
                pass
            finally:
                writer.close()

        try:
            server = await asyncio.start_server(handle_client, "127.0.0.1", port)
        except OSError:
            server = None

    start = time.monotonic()
    cycle = 0
    try:
        while duration_sec <= 0 or (time.monotonic() - start) < duration_sec:
            cycle += 1
            await async_fast_endpoint()
            # Offload valid sync work to AnyIO-style threadpool
            await loop.run_in_executor(pool, serialize_order_batch, 12000)
            # Worker 1 deliberately triggers Event Loop Blocking every other cycle!
            if worker_id == 1 and cycle % 2 == 1:
                sync_block_erp_lookup(1.4)
            else:
                await asyncio.sleep(0.35)
    finally:
        if server is not None:
            server.close()
        pool.shutdown(wait=False)


def _run_worker(worker_id: int, duration_sec: float, port: int) -> None:
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    asyncio.run(_worker_loop(worker_id, duration_sec, port))


def main() -> None:
    parser = argparse.ArgumentParser(description="Multi-worker FastAPI/ASGI fault-injection target")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--duration", type=float, default=30.0, help="Run duration in seconds (0=forever)")
    parser.add_argument("--port", type=int, default=18081)
    args = parser.parse_args()

    procs = []
    for wid in range(1, args.workers + 1):
        p = multiprocessing.Process(
            target=_run_worker,
            args=(wid, args.duration, args.port if wid == 1 else 0),
            name=f"uvicorn-worker-{wid}",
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
        f"[target_fastapi] Master PID={os.getpid()} spawned {len(procs)} ASGI workers: "
        f"{[p.pid for p in procs]}",
        flush=True,
    )

    for p in procs:
        p.join()


if __name__ == "__main__":
    main()
