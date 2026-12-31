"""Tru_deals FastAPI Main Application.

Serves:
- /api/* REST API & /api/webhooks/telegram
- /health & /api/health
- Built React SPA static files from frontend/dist (single deployable service for Render ₹0 tier!)
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.routes import auth, automation, dashboard, deals, integrations, links, reports, webhook
from app.automation.pipeline import recover_interrupted_jobs
from app.core.config import get_settings
from app.core.database import Base, get_engine, get_session_factory
from app.core.seed import seed_initial_data


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Initialize schema tables (safe no-op if already migrated via Alembic)
    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    db = get_session_factory()()
    try:
        seed_initial_data(db)
        recover_interrupted_jobs(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title=f"{settings.app_name} API",
        version="1.0.0",
        description="Production-oriented affiliate automation & revenue analytics platform for Amazon India.",
        lifespan=lifespan,
        docs_url="/api/docs" if not settings.is_production else None,
        redoc_url=None,
    )

    # Restricted CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token", "Authorization"],
    )

    # Security response headers middleware
    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    # Health endpoints (for Render & monitoring)
    @app.get("/health", tags=["health"])
    @app.get("/api/health", tags=["health"])
    def health_check() -> JSONResponse:
        db_ok = False
        db_type = "unknown"
        try:
            url = settings.resolved_database_url
            db_type = "postgresql" if url.startswith("postgresql") else "sqlite"
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
                db_ok = True
        except Exception:
            db_ok = False
        status_code = 200 if db_ok else 503
        return JSONResponse(
            status_code=status_code,
            content={
                "status": "ok" if db_ok else "degraded",
                "app": settings.app_name,
                "env": settings.app_env,
                "database": {"connected": db_ok, "dialect": db_type},
                "timezone": settings.app_timezone,
            },
        )

    # Register API routers
    app.include_router(auth.router)
    app.include_router(dashboard.router)
    app.include_router(deals.router)
    app.include_router(links.router)
    app.include_router(automation.router)
    app.include_router(reports.router)
    app.include_router(integrations.router)
    app.include_router(webhook.router)

    # Single-service SPA static asset serving (frontend/dist copied into backend/app/static or ../frontend/dist)
    static_candidates = [
        Path(__file__).resolve().parent / "static",
        Path(__file__).resolve().parent.parent.parent / "frontend" / "dist",
    ]
    dist_dir = next((p for p in static_candidates if (p / "index.html").is_file()), None)

    if dist_dir is not None:
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> Response:
            if full_path.startswith("api/"):
                return JSONResponse(status_code=404, content={"detail": "API route not found."})
            target = (dist_dir / full_path).resolve()
            if full_path and target.is_file() and str(target).startswith(str(dist_dir.resolve())):
                return FileResponse(str(target))
            return FileResponse(str(dist_dir / "index.html"))

    return app


app = create_app()
