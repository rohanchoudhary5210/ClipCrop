"""Same-origin HTTPS dashboard and API for an existing CreatorOS workspace."""

from __future__ import annotations

import asyncio
import ipaddress
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from creatoros.dashboard.auth import AgentAccess, DashboardAuth
from creatoros.dashboard.reels import make_reel_router
from creatoros.dashboard.routes import make_router
from creatoros.errors import (
    ApprovalRequiredError, ConcurrencyError, CreatorOSError, DuplicateRecordError,
    LifecycleError, PathSecurityError, RecordNotFoundError, TransactionRecoveryRequired, ValidationError,
)
from creatoros.reels import ReelError
from creatoros.reels.brains import BrainUnavailable
from creatoros.reels.runner import ReelRunner
from creatoros.storage import StorageEngine


def create_app(
    root: Path, *, origin: str = "https://127.0.0.1:8420", owner_key: Path | None = None,
    assets_dir: Path | None = None, agent: AgentAccess | None = None, clock: Callable[[], float] = time.monotonic,
    reel_runner: ReelRunner | None = None,
) -> FastAPI:
    endpoint = urlsplit(origin)
    if endpoint.hostname != "127.0.0.1" or endpoint.port is None or not 1024 <= endpoint.port <= 65535:
        raise ValueError("The dashboard requires the 127.0.0.1 HTTPS origin and an explicit port from 1024 to 65535.")
    if origin != f"https://127.0.0.1:{endpoint.port}":
        raise ValueError("The dashboard requires the exact loopback HTTPS origin.")
    storage = StorageEngine(root)
    auth = DashboardAuth(storage, owner_key, agent=agent, clock=clock)
    runner = reel_runner or ReelRunner(storage)

    async def cleanup_expired_sessions() -> None:
        while True:
            await asyncio.sleep(15)
            await asyncio.to_thread(auth.prune)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        with storage.locked():
            storage.load_config()
        await asyncio.to_thread(runner.recover)
        cleanup = asyncio.create_task(cleanup_expired_sessions())
        try:
            yield
        finally:
            runner.shutdown(wait=False)
            cleanup.cancel()
            await asyncio.gather(cleanup, return_exceptions=True)
            auth.clear()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False)

    @app.middleware("http")
    async def enforce_browser_boundary(request: Request, call_next):
        try:
            local_peer = request.client is not None and ipaddress.ip_address(request.client.host).is_loopback
        except ValueError:
            local_peer = False
        if not local_peer or request.url.scheme != "https" or request.headers.getlist("host") != [endpoint.netloc]:
            response = JSONResponse({"detail": "Use the configured loopback HTTPS origin."}, status_code=403)
        elif request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.getlist("origin") != [origin]:
            response = JSONResponse({"detail": "The request origin is not authorized."}, status_code=403)
        elif request.method not in {"GET", "HEAD", "OPTIONS"} and (
            request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json"
        ):
            response = JSONResponse({"detail": "Use an application/json request."}, status_code=415)
        else:
            response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
            "form-action 'self'; img-src 'self' data:; connect-src 'self'"
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, _exc: RequestValidationError):
        # Pydantic's default error may repeat submitted credentials.
        return JSONResponse({"detail": "Check the supplied fields and their formats."}, status_code=422)

    @app.exception_handler(CreatorOSError)
    async def domain_error(_request: Request, exc: CreatorOSError):
        if isinstance(exc, PathSecurityError):
            return JSONResponse({"detail": "A workspace path failed validation."}, status_code=400)
        if isinstance(exc, RecordNotFoundError):
            code = 404
        elif isinstance(exc, (ConcurrencyError, DuplicateRecordError, LifecycleError, ApprovalRequiredError, TransactionRecoveryRequired)):
            code = 409
        elif isinstance(exc, ValidationError):
            code = 400
        elif isinstance(exc, BrainUnavailable):
            code = 409
        elif isinstance(exc, ReelError):
            code = 422
        else:
            return JSONResponse({"detail": "ClipCrop could not complete the workspace operation."}, status_code=503)
        return JSONResponse({"detail": str(exc)}, status_code=code)

    app.include_router(make_router(storage, auth))
    app.include_router(make_reel_router(storage, auth, runner))
    dist = (assets_dir or storage.root / "dashboard" / "web" / "dist").resolve()
    index_file = dist / "index.html"
    asset_bundle = dist / "assets"
    built_frontend = (
        dist != storage.root and index_file.is_file() and not index_file.is_symlink()
        and asset_bundle.is_dir() and asset_bundle.resolve() == asset_bundle
    )
    if built_frontend:
        app.mount("/assets", StaticFiles(directory=asset_bundle), name="assets")

    @app.get("/")
    def index():
        if built_frontend:
            return FileResponse(index_file)
        return JSONResponse({"detail": "Build the dashboard frontend using dashboard/README.md."}, status_code=503)

    return app
