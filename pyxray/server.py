"""Loopback-only, single-user Studio with no endpoint for arbitrary filesystem paths."""

import asyncio
import json
import secrets
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from pyxray.discovery.procfs import is_python_cmdline
from pyxray.discovery.service_finder import discover_all_services, resolve_target
from pyxray.report.generator import STATIC, redacted, render_page
from pyxray.report.library import Library, validate
from pyxray.sampler.engine import SamplingEngine
from pyxray.sampler.env_check import check_sampling_environment
from pyxray.session import Session, update


class Start(BaseModel):
    pid: int = Field(gt=0)
    created: float | None = None
    interval: int = Field(default=500, ge=100, le=60000)
    window: int = Field(default=60, ge=1, le=600)
    strict: bool = False


class Export(BaseModel):
    confirm: bool = False
    redact: bool = False
    duration: int = Field(default=60, ge=1, le=1800)
    format: str = Field(default="html", pattern="^(html|json)$")

    def check(self):
        if not self.redact and not self.confirm:
            raise HTTPException(422, "confirmation_required")


def create_app(folder, source_roots=(), port=3000):
    library = Library(folder)
    roots = tuple(Path(p).resolve(strict=True) for p in source_roots)
    if any(not p.is_dir() for p in roots):
        raise ValueError("Invalid source root")
    token = secrets.token_urlsafe(32)
    lock = threading.Lock()
    session = None
    hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}

    @asynccontextmanager
    async def lifespan(app):
        yield
        if session:
            await run_in_threadpool(session.stop)

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    def allowed(headers):
        host = headers.get("host")
        return (
            host in hosts
            and headers.get("origin", f"http://{host}") == f"http://{host}"
            and headers.get("sec-fetch-site") not in ("cross-site", "same-site")
        )

    @app.middleware("http")
    async def auth(request: Request, call_next):
        if not allowed(request.headers) or (
            request.url.path.startswith("/api")
            and not secrets.compare_digest(token.encode(), request.headers.get("x-pyxray", "").encode())
        ):
            return Response(status_code=403)
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Frame-Options": "DENY",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
            }
        )
        return response

    @app.exception_handler(FileNotFoundError)
    def missing(request, exc):
        return JSONResponse({"detail": "not_found"}, 404)

    @app.exception_handler(RecursionError)
    @app.exception_handler(ValueError)
    def invalid(request, exc):
        return JSONResponse({"detail": "invalid_report"}, 400)

    @app.exception_handler(OSError)
    def storage_error(request, exc):
        return JSONResponse({"detail": "save_failed"}, 500)

    @app.get("/")
    def page():
        return HTMLResponse(render_page(token=token))

    @app.get("/studio.js")
    def js():
        return FileResponse(STATIC / "studio.js", media_type="text/javascript")

    @app.get("/studio.css")
    def css():
        return FileResponse(STATIC / "studio.css", media_type="text/css")

    @app.get("/api/v1/environment")
    def environment():
        return dict(**check_sampling_environment().to_dict(), roots=[str(p) for p in roots])

    @app.get("/api/v1/processes")
    def processes():
        return [s.to_dict() for s in discover_all_services()]

    @app.get("/api/v1/session")
    def status():
        return session.status() if session else None

    @app.post("/api/v1/session")
    def start(options: Start):
        nonlocal session
        import os

        with lock:
            if session and session.thread.is_alive():
                raise HTTPException(409, "busy")
            try:
                target = resolve_target(pid=options.pid)
                p = target.processes[options.pid]
                if options.created and p.created != options.created:
                    raise HTTPException(409, "exited")
                if os.getpid() in target.processes or not is_python_cmdline(p.cmdline, p.name):
                    raise HTTPException(400, "invalid_target")
                engine = SamplingEngine(
                    target,
                    options.window,
                    options.interval,
                    allow_procfs_fallback=not options.strict,
                    source_roots=roots,
                )
            except RuntimeError as exc:
                raise HTTPException(409, "unavailable") from exc
            session = Session(engine, library)
            session.thread.start()
            return session.status()

    def get_session(sid):
        active = session
        if not active or active.id != sid:
            raise HTTPException(409, "changed")
        return active

    @app.delete("/api/v1/session/{sid}")
    def stop(sid: str):
        with lock:
            s = get_session(sid)
            s.stop()
            return s.status()

    @app.post("/api/v1/session/{sid}/save")
    def save(sid: str, options: Export):
        options.check()
        try:
            return {"id": get_session(sid).save(options.redact)}
        except RuntimeError as exc:
            raise HTTPException(409, "empty") from exc

    @app.post("/api/v1/session/{sid}/record")
    def record(sid: str, options: Export):
        options.check()
        s = get_session(sid)
        try:
            s.start_record(options.duration, options.redact)
        except RuntimeError as exc:
            raise HTTPException(409, "busy") from exc
        return s.status()

    @app.delete("/api/v1/session/{sid}/record")
    def finish(sid: str):
        s = get_session(sid)
        s.finish_record()
        return s.status()

    @app.websocket("/api/v1/session/{sid}/stream")
    async def stream(socket: WebSocket, sid: str):
        headers = socket.headers
        if (
            not allowed(headers)
            or not headers.get("origin")
            or headers.get("sec-websocket-protocol") != token
        ):
            await socket.close(code=1008)
            return
        await socket.accept(subprotocol=token)
        prev = state = None
        try:
            while session and session.id == sid:
                s = session
                latest = s.engine.ring_buffer.latest()
                now = s.status()
                if now != state or (
                    latest and (not prev or latest.timestamp_ms != prev["meta"]["endTimeMs"])
                ):
                    current = await run_in_threadpool(s.view)
                    msg = update(prev, current) if current is not prev else {}
                    msg["status"] = now
                    # At most one queued update per reader, and never block the producer.
                    await asyncio.wait_for(
                        socket.send_text(await run_in_threadpool(json.dumps, msg, ensure_ascii=False)), 5
                    )
                    state, prev = now, current
                if not now["running"] and not now["saving"] and now["remaining"] is None:
                    break
                await asyncio.sleep(0.12)
            await socket.close(code=1000)
        except (WebSocketDisconnect, asyncio.TimeoutError, OSError, RuntimeError):
            return

    @app.get("/api/v1/reports")
    def reports():
        return library.list()

    @app.post("/api/v1/reports")
    async def import_report(request: Request):
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 128 * 1024**2:
                raise HTTPException(413, "too_large")

        def store():
            data = validate(json.loads(body))
            return {"id": library.save(data)}

        return await run_in_threadpool(store)

    @app.get("/api/v1/reports/{key}")
    def read(key: str):
        return JSONResponse(library.read(key))

    @app.get("/api/v1/reports/{key}/sources/{digest}")
    def source(key: str, digest: str):
        content = library.read(key)["sources"].get(digest)
        if content is None:
            raise HTTPException(404)
        return Response(content, media_type="text/plain")

    @app.post("/api/v1/reports/{key}/export")
    def download(key: str, options: Export):
        options.check()
        data = library.read(key)
        if options.redact:
            data = redacted(data)
        response = HTMLResponse(render_page(data)) if options.format == "html" else JSONResponse(data)
        response.headers["Content-Disposition"] = f'attachment; filename="pyxray_{key}.{options.format}"'
        return response

    @app.delete("/api/v1/reports/{key}")
    def delete(key: str):
        library.delete(key)
        return dict(deleted=True)

    return app


def serve(args):
    import uvicorn

    if not 1 <= args.port <= 65535:
        raise ValueError("Invalid port")
    app = create_app(args.reports_dir, args.source_root, args.port)
    print(f"pyxray · http://127.0.0.1:{args.port}", flush=True)
    uvicorn.run(
        app, host="127.0.0.1", port=args.port, access_log=False, proxy_headers=False, log_level="warning"
    )
