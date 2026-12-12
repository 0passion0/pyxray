"""Stack frame categorization and thread state classification for Python / Django / FastAPI."""

from __future__ import annotations

from functools import lru_cache
from typing import List, Tuple

from pyxray.models import FrameCategory, StackFrame, ThreadState

_IDLE_FUNCS = (
    "epoll.poll",
    "poll",
    "select",
    "kqueue",
    "_run_once",
    "wait_for_events",
    "sleep_until_signal",
    "arbiter.sleep",
    "sleep",
    "get",
    "serve_forever",
    "_worker",
    "wait",
    "accept",
    "main_loop",
)

_IDLE_FILES = (
    "selectors.py",
    "asyncio/base_events.py",
    "uvloop/loop.pyx",
    "concurrent/futures/thread.py",
    "gunicorn/arbiter.py",
    "gunicorn/workers/sync.py",
    "uvicorn/server.py",
    "uvicorn/supervisors",
    "multiprocessing/connection.py",
    "queue.py",
)

_LOCK_PATTERNS = (
    "lock.acquire",
    "rlock.acquire",
    "acquire_lock",
    "condition.wait",
    "semaphore.acquire",
    "threading.py:acquire",
    "futex_wait",
    "inventory_cache_lock",
)

_DB_PATTERNS = (
    "django/db/",
    "django.db",
    "psycopg2",
    "pymysql",
    "mysqlclient",
    "sqlite3",
    "sqlalchemy",
    "asyncpg",
    "pymongo",
    "redis/connection",
    "cursor.execute",
    "execute_sql",
    "sql_compiler",
)

_NET_IO_PATTERNS = (
    "requests/",
    "urllib3/",
    "httpx/",
    "aiohttp/",
    "http/client.py",
    "socket.py",
    "ssl.py",
    "urllib/request.py",
    "recv_into",
    "sock_recv",
    "send_request",
    "time.sleep",
)

_FRAMEWORK_MAP: List[Tuple[str, str]] = [
    ("django/middleware", "Django Middleware"),
    ("django/core/handlers", "Django WSGI Handler"),
    ("django/views", "Django View"),
    ("django/template", "Django Template"),
    ("rest_framework/serializers", "DRF Serializer"),
    ("rest_framework/views", "DRF APIView"),
    ("rest_framework/", "Django REST Framework"),
    ("django/", "Django Framework"),
    ("fastapi/routing", "FastAPI Route"),
    ("fastapi/dependencies", "FastAPI Depends"),
    ("fastapi/", "FastAPI"),
    ("starlette/concurrency", "AnyIO ThreadPool"),
    ("starlette/routing", "Starlette Router"),
    ("starlette/middleware", "Starlette Middleware"),
    ("starlette/", "Starlette ASGI"),
    ("pydantic/", "Pydantic Validation"),
    ("anyio/_backends", "AnyIO ThreadPool"),
    ("anyio/", "AnyIO Runtime"),
    ("uvicorn/", "Uvicorn ASGI"),
    ("hypercorn/", "Hypercorn ASGI"),
    ("gunicorn/", "Gunicorn WSGI"),
    ("uvloop/", "uvloop Event Loop"),
    ("asyncio/", "Asyncio Event Loop"),
    ("celery/", "Celery Runtime"),
]

_STDLIB_HINTS = (
    "/usr/lib/python",
    "/usr/local/lib/python",
    "/usr/lib/",
    "/usr/local/lib/",
    "lib/python",
    "site-packages/",
    "dist-packages/",
    ".venv/",
    "/venv/",
    "virtualenv/",
    "conda/",
    "pyenv/",
    "<frozen ",
    "<string>",
    "importlib",
    "runpy.py",
    "threading.py",
    "multiprocessing/",
    "concurrent/futures/",
    "logging/",
    "json/",
    "encodings/",
    "functools.py",
    "typing.py",
    "abc.py",
    "posixpath.py",
    "genericpath.py",
)


def is_redundant_system_frame(frame: StackFrame) -> bool:
    """Return True if frame is Python stdlib, pip package, framework wrapper, or idle boilerplate."""
    return frame.category in (
        FrameCategory.FRAMEWORK,
        FrameCategory.STDLIB_THIRDPARTY,
        FrameCategory.IDLE,
    )


def pick_primary_frame(frames: List[StackFrame]) -> StackFrame | None:
    """Prioritize user business code first, then direct IO/lock cause, then top frame."""
    for f in frames:
        if f.category == FrameCategory.BUSINESS:
            return f
    for f in frames:
        if f.category in (FrameCategory.LOCK, FrameCategory.DB_IO, FrameCategory.NET_IO):
            return f
    return frames[0] if frames else None


@lru_cache(maxsize=16384)
def classify_frame(filename: str, function: str, line: int, module: str = "") -> StackFrame:
    """Categorize a single stack frame into business, framework, DB IO, Net IO, lock, idle, or stdlib."""
    norm_file = filename.replace("\\", "/")
    low_file = norm_file.lower()
    low_func = function.lower()
    combined = f"{low_file}:{low_func}"

    # 1. Explicit lock contention
    if any(p in combined for p in _LOCK_PATTERNS) or (
        "threading.py" in low_file and low_func in ("acquire", "wait", "_acquire_restore")
    ):
        return StackFrame(
            filename=norm_file,
            function=function,
            line=line,
            category=FrameCategory.LOCK,
            sub_tag="线程锁竞争",
            module=module,
        )

    # 2. DB / ORM I/O
    if any(p in combined for p in _DB_PATTERNS) or "orm" in low_func and "query" in low_func:
        sub = "Django ORM / SQL" if "django" in combined or "orm" in combined else "数据库 SQL IO"
        return StackFrame(
            filename=norm_file,
            function=function,
            line=line,
            category=FrameCategory.DB_IO,
            sub_tag=sub,
            module=module,
        )

    # 3. Network / Blocking sleep I/O
    if any(p in combined for p in _NET_IO_PATTERNS):
        sub = "同步 Sleep 阻塞" if "sleep" in low_func and "async" not in low_func else "网络/HTTP IO"
        return StackFrame(
            filename=norm_file,
            function=function,
            line=line,
            category=FrameCategory.NET_IO,
            sub_tag=sub,
            module=module,
        )

    # 4. Known idle loop / worker pool wait frames
    if any(f in low_file for f in _IDLE_FILES) and any(fn in low_func for fn in _IDLE_FUNCS):
        return StackFrame(
            filename=norm_file,
            function=function,
            line=line,
            category=FrameCategory.IDLE,
            sub_tag="空闲等待循环",
            module=module,
        )

    # 5. Framework frames (Django / FastAPI / ASGI / WSGI / Pydantic / AnyIO)
    for pattern, tag in _FRAMEWORK_MAP:
        if pattern in low_file:
            return StackFrame(
                filename=norm_file,
                function=function,
                line=line,
                category=FrameCategory.FRAMEWORK,
                sub_tag=tag,
                module=module,
            )

    # 6. Stdlib / third-party libraries
    if any(h in low_file for h in _STDLIB_HINTS):
        return StackFrame(
            filename=norm_file,
            function=function,
            line=line,
            category=FrameCategory.STDLIB_THIRDPARTY,
            sub_tag="标准库/第三方库",
            module=module,
        )

    # 7. Business application code
    sub_tag = "业务代码"
    if "views.py" in low_file:
        sub_tag = "Django View"
    elif "serializers.py" in low_file:
        sub_tag = "DRF Serializer"
    elif "middleware" in low_file:
        sub_tag = "业务 Middleware"
    elif "routers/" in low_file or "api/" in low_file or "endpoints" in low_file:
        sub_tag = "FastAPI Route"
    elif "services/" in low_file or "tasks" in low_file:
        sub_tag = "业务服务层"

    return StackFrame(
        filename=norm_file,
        function=function,
        line=line,
        category=FrameCategory.BUSINESS,
        sub_tag=sub_tag,
        module=module,
    )


def is_sync_blocking_frame(frame: StackFrame) -> bool:
    """Check if a frame represents a synchronous blocking call unsafe on an ASGI event loop."""
    low = f"{frame.filename}:{frame.function}".lower()
    if "async" in low and "sync_to_async" not in low:
        return False
    if frame.category in (FrameCategory.DB_IO, FrameCategory.NET_IO, FrameCategory.LOCK):
        if any(
            k in low
            for k in (
                "requests",
                "urllib3",
                "http/client",
                "time.sleep",
                "sleep",
                "psycopg2",
                "pymysql",
                "sqlite3",
                "socket.recv",
                "lock.acquire",
                "blocking_",
                "sync_",
            )
        ):
            return True
    if frame.category == FrameCategory.BUSINESS and any(
        k in low for k in ("sync_block", "blocking", "heavy_cpu", "compute_matrix")
    ):
        return True
    return False


def classify_thread_state(
    frames: List[StackFrame],
    is_main: bool,
    framework: str,
    os_state: str = "S",
    wchan: str = "",
) -> ThreadState:
    """Infer semantic thread state from its stack frames, OS state, and framework context."""
    is_asgi = "fastapi" in framework.lower() or "asgi" in framework.lower()

    if not frames:
        if os_state == "R":
            return ThreadState.CPU_RUNNING
        if "futex" in wchan:
            return ThreadState.LOCK_WAIT
        if any(k in wchan for k in ("ep_poll", "poll", "select", "hrtimer", "nanosleep")):
            return ThreadState.IDLE
        return ThreadState.IDLE

    top = frames[0]

    # Check FastAPI / ASGI MainThread Event Loop Blocking first!
    if is_asgi and is_main:
        has_event_loop = any(
            "asyncio" in f.filename.lower()
            or "uvloop" in f.filename.lower()
            or "uvicorn" in f.filename.lower()
            or "event_loop" in f.function.lower()
            for f in frames
        )
        if has_event_loop and any(is_sync_blocking_frame(f) for f in frames[:6]):
            return ThreadState.EVENT_LOOP_BLOCKED

    # Lock wait
    if top.category == FrameCategory.LOCK or any(f.category == FrameCategory.LOCK for f in frames[:2]):
        return ThreadState.LOCK_WAIT

    # Idle
    if top.category == FrameCategory.IDLE:
        return ThreadState.IDLE

    # DB or Network I/O wait
    if top.category in (FrameCategory.DB_IO, FrameCategory.NET_IO):
        return ThreadState.IO_WAIT

    # Business / framework running on CPU
    if os_state == "R" or top.category in (FrameCategory.BUSINESS, FrameCategory.FRAMEWORK):
        return ThreadState.CPU_RUNNING

    return ThreadState.IO_WAIT
