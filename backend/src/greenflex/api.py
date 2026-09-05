from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from greenflex.catalog import seed_catalog
from greenflex.concierge.router import router as concierge_router
from greenflex.config import get_settings
from greenflex.container import build_container
from greenflex.db import Base, SessionFactory, engine
from greenflex.domain import DomainError
from greenflex.logging import configure_logging
from greenflex.routes import router
from greenflex.security import LocalSecurityMiddleware

settings = get_settings()


def _find_frontend_dist() -> Path | None:
    """Locate the built frontend directory (apps/web/dist)."""
    # Allow explicit override via env var
    override = os.environ.get("GREENFLEX_FRONTEND_DIST")
    if override and Path(override).is_dir():
        return Path(override)
    # Search relative to this file and common working directories
    candidates = [
        Path(__file__).resolve().parents[3] / "apps" / "web" / "dist",
        Path.cwd() / "apps" / "web" / "dist",
        Path.cwd().parent / "apps" / "web" / "dist",
    ]
    for p in candidates:
        if p.is_dir() and (p / "index.html").exists():
            return p
    return None


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings.artifact_dir.mkdir(parents=True, exist_ok=True)
    # Auto-create tables on startup (SQLite; for production use migrations)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    # Auto-seed model catalog if empty
    async with SessionFactory() as session:
        await seed_catalog(session)
    yield


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(
        title="GreenGrid API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.container = build_container()
    app.add_middleware(LocalSecurityMiddleware)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["127.0.0.1", "localhost", "testserver"],
    )
    app.include_router(router)
    app.include_router(concierge_router)

    @app.exception_handler(DomainError)
    async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "message": exc.message},
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.web_origin],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "X-Correlation-ID", "X-Admin-Token"],
    )

    @app.get("/health/live", tags=["health"])
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"])
    async def ready() -> dict[str, str]:
        return {"status": "ready"}

    @app.get("/metrics", response_class=PlainTextResponse, include_in_schema=False)
    async def metrics() -> str:
        return "greenflex_up 1\n"

    # --- Serve built frontend (single-port deployment) ---
    frontend_dist = _find_frontend_dist()
    if frontend_dist:
        app.mount(
            "/assets",
            StaticFiles(directory=str(frontend_dist / "assets")),
            name="assets",
        )

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa_catch_all(full_path: str) -> FileResponse:
            # Serve static files if they exist, otherwise fall back to index.html (SPA routing)
            file_path = frontend_dist / full_path
            if full_path and file_path.is_file():
                return FileResponse(str(file_path))
            return FileResponse(str(frontend_dist / "index.html"))

    return app


app = create_app()
