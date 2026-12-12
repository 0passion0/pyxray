"""Generates full 60-second (120 snapshots) multi-process diagnostic reports for FastAPI & Django."""

from __future__ import annotations

import os
from typing import Any, Dict, List

from pyxray.analyzer.classifier import classify_frame, classify_thread_state
from pyxray.demo_code import demo_sources
from pyxray.models import (
    ProcessInfo,
    ProcessMetrics,
    Snapshot,
    StackFrame,
    ThreadSample,
)
from pyxray.report.generator import generate_html_report


def _f(filename: str, func: str, line: int) -> StackFrame:
    return classify_frame(filename, func, line)


def build_fastapi_60s_snapshots(start_ms: int) -> List[Snapshot]:
    """120 snapshots (0s -> 60s @ 500ms) of a 3-process FastAPI/Uvicorn service with Event Loop Blocking."""
    procs = {
        20410: ProcessInfo(
            20410,
            1,
            "Master",
            "uvicorn",
            "python3 -m uvicorn app.main:app --host 0.0.0.0 --workers 2",
            "FastAPI / ASGI",
        ),
        20411: ProcessInfo(
            20411,
            20410,
            "Worker",
            "uvicorn",
            "python3 -m uvicorn app.main:app --worker-id 1",
            "FastAPI / ASGI",
            1,
        ),
        20412: ProcessInfo(
            20412,
            20410,
            "Worker",
            "uvicorn",
            "python3 -m uvicorn app.main:app --worker-id 2",
            "FastAPI / ASGI",
            2,
        ),
    }

    snapshots: List[Snapshot] = []
    for i in range(120):
        ts = start_ms + i * 500
        # Worker 1 MainThread experiences severe sync event-loop blocking bursts (e.g. 6s-18s, 28s-42s, 48s-57s)
        w1_blocking = (12 <= i < 36) or (56 <= i < 84) or (96 <= i < 114)
        w1_route_pydantic = (38 <= i < 48) or (86 <= i < 92)
        w2_busy = (i % 10) in (1, 2, 3, 6, 7)
        anyio_busy = (i % 7) in (0, 1, 2)

        # Realistic memory telemetry:
        # - Master shares ~34 MB code/runtime pages with workers (PSS << RSS)
        # - Worker 1 experiences genuine monotonic memory accumulation (+24.8 MB over 60s) from unbounded cache/response retention
        # - Worker 2 stays flat but holds low CoW share due to Uvicorn spawn worker duplicate loading
        w1_rss = round(146.4 + i * 0.21 + (2.4 if w1_blocking else 0.0), 1)
        w1_shared = 28.4
        w1_uss = round(w1_rss - w1_shared, 1)
        w1_pss = round(w1_uss + w1_shared / 3.0, 1)

        w2_rss = round(134.2 + (i % 6) * 0.35 + (1.8 if w2_busy else 0.0), 1)
        w2_shared = 27.6
        w2_uss = round(w2_rss - w2_shared, 1)
        w2_pss = round(w2_uss + w2_shared / 3.0, 1)

        metrics = {
            20410: ProcessMetrics(
                20410, 0.8, 46.4, 1, 14, 2, "S", pss_mb=22.6, uss_mb=10.8, shared_mb=35.6
            ),
            20411: ProcessMetrics(
                20411,
                64.2 if w1_blocking else (28.5 if w1_route_pydantic else 4.2),
                w1_rss,
                4,
                48 + (i // 10),
                22 if w1_blocking else 9,
                "R" if w1_blocking else "S",
                pss_mb=w1_pss,
                uss_mb=w1_uss,
                shared_mb=w1_shared,
            ),
            20412: ProcessMetrics(
                20412,
                21.4 if w2_busy else 3.1,
                w2_rss,
                4,
                36,
                11,
                "R" if w2_busy else "S",
                pss_mb=w2_pss,
                uss_mb=w2_uss,
                shared_mb=w2_shared,
            ),
        }

        threads: Dict[str, ThreadSample] = {}

        # Master MainThread (always normal supervisor poll)
        m_frames = [
            _f("selectors.py", "select", 468),
            _f("uvicorn/supervisors/multiprocess.py", "run", 104),
        ]
        threads["20410:20410"] = ThreadSample(
            20410,
            20410,
            "MainThread",
            True,
            classify_thread_state(m_frames, True, "FastAPI / ASGI", "S"),
            m_frames,
            active=False,
        )

        # Worker 1 MainThread — Event Loop Blocker!
        if w1_blocking:
            if i < 65:
                w1_main_frames = [
                    _f("urllib3/connectionpool.py", "urlopen", 789),
                    _f("requests/sessions.py", "send", 703),
                    _f("app/api/orders.py", "sync_block_erp_lookup", 22),
                    _f("fastapi/routing.py", "run_endpoint_function", 191),
                    _f("starlette/routing.py", "app", 76),
                    _f("uvicorn/protocols/http/h11_impl.py", "run_asgi", 408),
                    _f("asyncio/base_events.py", "_run_once", 1922),
                ]
            else:
                w1_main_frames = [
                    _f("time.sleep", "sleep", 1),
                    _f("app/api/orders.py", "sync_block_erp_lookup", 24),
                    _f("fastapi/routing.py", "run_endpoint_function", 191),
                    _f("starlette/routing.py", "app", 76),
                    _f("uvicorn/protocols/http/h11_impl.py", "run_asgi", 408),
                    _f("asyncio/base_events.py", "_run_once", 1922),
                ]
        elif w1_route_pydantic:
            w1_main_frames = [
                _f("pydantic/main.py", "model_validate", 509),
                _f("app/api/orders.py", "list_orders_async", 16),
                _f("fastapi/dependencies/utils.py", "solve_dependencies", 611),
                _f("fastapi/routing.py", "run_endpoint_function", 191),
                _f("uvicorn/protocols/http/h11_impl.py", "run_asgi", 408),
            ]
        else:
            w1_main_frames = [
                _f("asyncio/base_events.py", "_run_once", 1886),
                _f("selectors.py", "select", 468),
                _f("uvicorn/server.py", "main_loop", 214),
            ]
        threads["20411:20411"] = ThreadSample(
            20411,
            20411,
            "MainThread",
            True,
            classify_thread_state(
                w1_main_frames, True, "FastAPI / ASGI", "R" if w1_blocking or w1_route_pydantic else "S"
            ),
            w1_main_frames,
            active=w1_blocking or w1_route_pydantic,
        )

        # Worker 1 AnyIO ThreadPool-1 (healthy async offload)
        if anyio_busy:
            a1_frames = [
                _f("app/services/order_serializer.py", "build_invoice_pdf", 6),
                _f("starlette/concurrency.py", "run_in_threadpool", 41),
                _f("anyio/_backends/_asyncio.py", "run_sync_in_worker_thread", 2144),
            ]
        else:
            a1_frames = [
                _f("queue.py", "get", 171),
                _f("concurrent/futures/thread.py", "_worker", 81),
            ]
        threads["20411:20421"] = ThreadSample(
            20411,
            20421,
            "AnyIO-Worker-1",
            False,
            classify_thread_state(a1_frames, False, "FastAPI / ASGI", "R" if anyio_busy else "S"),
            a1_frames,
            active=anyio_busy,
        )

        # Worker 1 AnyIO ThreadPool-2 (idle most of the time)
        a2_frames = [
            _f("queue.py", "get", 171),
            _f("concurrent/futures/thread.py", "_worker", 81),
        ]
        threads["20411:20422"] = ThreadSample(
            20411,
            20422,
            "AnyIO-Worker-2",
            False,
            classify_thread_state(a2_frames, False, "FastAPI / ASGI", "S"),
            a2_frames,
            active=False,
        )

        # Worker 2 MainThread (healthy async ASGI worker)
        if w2_busy:
            w2_main_frames = [
                _f("app/api/orders.py", "get_order_detail_async", 11),
                _f("fastapi/dependencies/utils.py", "solve_dependencies", 598),
                _f("fastapi/routing.py", "run_endpoint_function", 191),
                _f("uvicorn/protocols/http/h11_impl.py", "run_asgi", 408),
            ]
        else:
            w2_main_frames = [
                _f("asyncio/base_events.py", "_run_once", 1886),
                _f("selectors.py", "select", 468),
                _f("uvicorn/server.py", "main_loop", 214),
            ]
        threads["20412:20412"] = ThreadSample(
            20412,
            20412,
            "MainThread",
            True,
            classify_thread_state(w2_main_frames, True, "FastAPI / ASGI", "R" if w2_busy else "S"),
            w2_main_frames,
            active=w2_busy,
        )

        # Worker 2 AnyIO ThreadPool-1 (async DB query)
        w2_db = (i % 6) in (2, 3)
        if w2_db:
            w2_a1_frames = [
                _f("asyncpg/connection.py", "fetch", 634),
                _f("app/services/order_repo.py", "query_recent_orders", 6),
                _f("starlette/concurrency.py", "run_in_threadpool", 41),
            ]
        else:
            w2_a1_frames = [
                _f("queue.py", "get", 171),
                _f("concurrent/futures/thread.py", "_worker", 81),
            ]
        threads["20412:20431"] = ThreadSample(
            20412,
            20431,
            "AnyIO-Worker-1",
            False,
            classify_thread_state(w2_a1_frames, False, "FastAPI / ASGI", "S"),
            w2_a1_frames,
            active=w2_db,
        )

        snapshots.append(Snapshot(ts, procs, metrics, threads, sources=demo_sources(threads), demo=True))

    return snapshots


def build_django_60s_snapshots(start_ms: int) -> List[Snapshot]:
    """120 snapshots (0s -> 60s @ 500ms) of a Gunicorn + Django WSGI service with Slow ORM, Lock Contention, & CPU Hotspot."""
    procs = {
        31800: ProcessInfo(
            31800,
            1,
            "Master",
            "gunicorn",
            "gunicorn ecommerce.wsgi:application --workers 2 --threads 4",
            "Django / WSGI",
        ),
        31801: ProcessInfo(
            31801,
            31800,
            "Worker",
            "gunicorn",
            "gunicorn: worker [ecommerce.wsgi:application]",
            "Django / WSGI",
            1,
        ),
        31802: ProcessInfo(
            31802,
            31800,
            "Worker",
            "gunicorn",
            "gunicorn: worker [ecommerce.wsgi:application]",
            "Django / WSGI",
            2,
        ),
    }

    snapshots: List[Snapshot] = []
    for i in range(120):
        ts = start_ms + i * 500
        w1_sql = 4 <= i < 88
        w1_lock_contend = 20 <= i < 95
        w2_cpu_burn = (10 <= i < 76) or (92 <= i < 116)

        # Realistic Gunicorn + Django memory behavior:
        # - Master loads base Python/Gunicorn (54.2 MB RSS, ~41 MB shared)
        # - Worker 1 & Worker 2 both have low CoW share (~14% shared) due to missing --preload (duplicate Django apps/ORM/pricing matrix!)
        # - Worker 1 additionally spikes +22 MB during slow ORM bulk export and retains +14.2 MB
        w1_export_spike = 18.5 if (24 <= i < 72) else 0.0
        w1_rss = round(242.0 + i * 0.12 + w1_export_spike + (i % 5) * 0.4, 1)
        w1_shared = 34.2
        w1_uss = round(w1_rss - w1_shared, 1)
        w1_pss = round(w1_uss + w1_shared / 3.0, 1)

        w2_rss = round(231.4 + (11.2 if w2_cpu_burn else 0.0) + (i % 4) * 0.5, 1)
        w2_shared = 32.8
        w2_uss = round(w2_rss - w2_shared, 1)
        w2_pss = round(w2_uss + w2_shared / 3.0, 1)

        metrics = {
            31800: ProcessMetrics(
                31800, 0.4, 54.2, 1, 12, 1, "S", pss_mb=26.6, uss_mb=12.8, shared_mb=41.4
            ),
            31801: ProcessMetrics(
                31801,
                32.8 if w1_sql else 11.4,
                w1_rss,
                5,
                62,
                18,
                "S",
                pss_mb=w1_pss,
                uss_mb=w1_uss,
                shared_mb=w1_shared,
            ),
            31802: ProcessMetrics(
                31802,
                96.4 if w2_cpu_burn else 9.8,
                w2_rss,
                4,
                44,
                14,
                "R" if w2_cpu_burn else "S",
                pss_mb=w2_pss,
                uss_mb=w2_uss,
                shared_mb=w2_shared,
            ),
        }

        threads: Dict[str, ThreadSample] = {}

        # Master arbiter
        m_frames = [
            _f("gunicorn/arbiter.py", "sleep", 564),
            _f("gunicorn/arbiter.py", "run", 202),
        ]
        threads["31800:31800"] = ThreadSample(
            31800,
            31800,
            "MainThread",
            True,
            classify_thread_state(m_frames, True, "Django / WSGI", "S"),
            m_frames,
            active=False,
        )

        # Worker 1 Thread-1: Django ORM Slow SQL (68%+ of window!)
        if w1_sql:
            t1_frames = [
                _f("psycopg2/extensions.py", "cursor.execute", 140),
                _f("django/db/backends/utils.py", "_execute", 85),
                _f("django/db/models/sql/compiler.py", "execute_sql", 1562),
                _f("app/orders/views.py", "export_slow_orders_view", 11),
                _f("django/core/handlers/base.py", "_get_response", 197),
                _f("django/middleware/common.py", "__call__", 108),
                _f("gunicorn/workers/gthread.py", "handle_request", 282),
            ]
        else:
            t1_frames = [
                _f("rest_framework/serializers.py", "to_representation", 522),
                _f("app/orders/views.py", "export_slow_orders_view", 12),
                _f("django/core/handlers/base.py", "_get_response", 197),
            ]
        threads["31801:31811"] = ThreadSample(
            31801,
            31811,
            "ThreadPoolExecutor-0_1",
            True,
            classify_thread_state(t1_frames, True, "Django / WSGI", "S" if w1_sql else "R"),
            t1_frames,
            active=True,
        )

        # Worker 1 Thread-2: Lock Contention (stuck waiting on inventory_cache_lock!)
        if w1_lock_contend:
            t2_frames = [
                _f("threading.py", "acquire", 1074),
                _f("app/inventory/cache.py", "update_stock_with_lock", 14),
                _f("app/orders/views.py", "checkout_order_view", 16),
                _f("rest_framework/views.py", "dispatch", 509),
                _f("gunicorn/workers/gthread.py", "handle_request", 282),
            ]
        else:
            t2_frames = [
                _f("queue.py", "get", 171),
                _f("concurrent/futures/thread.py", "_worker", 81),
            ]
        threads["31801:31812"] = ThreadSample(
            31801,
            31812,
            "ThreadPoolExecutor-0_2",
            False,
            classify_thread_state(t2_frames, False, "Django / WSGI", "S"),
            t2_frames,
            active=w1_lock_contend,
        )

        # Worker 1 Thread-3: Idle pool thread
        t3_frames = [
            _f("queue.py", "get", 171),
            _f("concurrent/futures/thread.py", "_worker", 81),
        ]
        threads["31801:31813"] = ThreadSample(
            31801,
            31813,
            "ThreadPoolExecutor-0_3",
            False,
            classify_thread_state(t3_frames, False, "Django / WSGI", "S"),
            t3_frames,
            active=False,
        )

        # Worker 2 Thread-1: CPU Hotspot in pricing engine + DRF serializer
        if w2_cpu_burn:
            w2_t1_frames = [
                _f("app/pricing/engine.py", "compute_order_pricing_matrix", 4 if i % 2 == 0 else 5),
                _f("rest_framework/serializers.py", "to_representation", 522),
                _f("app/orders/views.py", "quote_pricing_view", 20),
                _f("django/core/handlers/base.py", "_get_response", 197),
                _f("gunicorn/workers/gthread.py", "handle_request", 282),
            ]
        else:
            w2_t1_frames = [
                _f("django/template/base.py", "render", 175),
                _f("app/orders/views.py", "render_invoice_html", 24),
                _f("django/core/handlers/base.py", "_get_response", 197),
            ]
        threads["31802:31821"] = ThreadSample(
            31802,
            31821,
            "ThreadPoolExecutor-1_1",
            True,
            classify_thread_state(w2_t1_frames, True, "Django / WSGI", "R" if w2_cpu_burn else "S"),
            w2_t1_frames,
            active=True,
        )

        # Worker 2 Thread-2: External payment gateway slow HTTP
        w2_net = 30 <= i < 72
        if w2_net:
            w2_t2_frames = [
                _f("requests/sessions.py", "send", 703),
                _f("app/payments/gateway.py", "verify_payment_callback", 5),
                _f("app/orders/views.py", "payment_webhook_view", 28),
                _f("gunicorn/workers/gthread.py", "handle_request", 282),
            ]
        else:
            w2_t2_frames = [
                _f("queue.py", "get", 171),
                _f("concurrent/futures/thread.py", "_worker", 81),
            ]
        threads["31802:31822"] = ThreadSample(
            31802,
            31822,
            "ThreadPoolExecutor-1_2",
            False,
            classify_thread_state(w2_t2_frames, False, "Django / WSGI", "S"),
            w2_t2_frames,
            active=w2_net,
        )

        snapshots.append(Snapshot(ts, procs, metrics, threads, sources=demo_sources(threads), demo=True))

    return snapshots


def generate_all_demo_reports(reports_dir: str = "reports") -> Dict[str, Any]:
    """Generate both 60-second standalone HTML + JSON preset reports into reports_dir."""
    os.makedirs(reports_dir, exist_ok=True)
    now_ms = 1_700_000_000_000

    fa_snaps = build_fastapi_60s_snapshots(now_ms)
    fa_payload = generate_html_report(
        snapshots=fa_snaps,
        output_path=os.path.join(reports_dir, "fastapi_event_loop_demo.html"),
        json_output_path=os.path.join(reports_dir, "fastapi_event_loop_demo.json"),
        service_name="orders-fastapi.service",
        discovery_mode="systemd",
        framework="FastAPI / ASGI",
        server_type="uvicorn",
        sample_interval_ms=500,
        sampler_backend="simulation",
    )

    dj_snaps = build_django_60s_snapshots(now_ms)
    dj_payload = generate_html_report(
        snapshots=dj_snaps,
        output_path=os.path.join(reports_dir, "django_orm_lock_demo.html"),
        json_output_path=os.path.join(reports_dir, "django_orm_lock_demo.json"),
        service_name="ecommerce_django:*",
        discovery_mode="supervisor",
        framework="Django / WSGI",
        server_type="gunicorn",
        sample_interval_ms=500,
        sampler_backend="simulation",
    )

    return {"fastapi": fa_payload["meta"], "django": dj_payload["meta"]}


if __name__ == "__main__":
    import json

    summary = generate_all_demo_reports()
    print(json.dumps(summary, ensure_ascii=False, indent=2))
