"""FastAPI application factory with middleware, request-ID tracing, and SPA static serving."""

from __future__ import annotations

import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.config import FRONTEND_DIR, configure_logging, get_settings
from backend.routes import router
from backend.services import AppContainer

logger = logging.getLogger(__name__)


def create_app(container: AppContainer | None = None) -> FastAPI:
    """Create and configure the SupportMind FastAPI application."""
    settings = get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app_container = container or AppContainer(settings=settings)
        app.state.container = app_container
        logger.info(
            "SupportMind starting | env=%s | memory_backend=%s | durable_memory=%s | "
            "groq_configured=%s | session_secret_configured=%s | customers=%d",
            app_container.settings.app_env,
            app_container.memory.backend_mode,
            app_container.memory.backend_mode == "hindsight_cloud",
            app_container.llm.is_configured,
            app_container.settings.has_valid_session_secret,
            len(app_container.registry.list_customers()),
        )
        try:
            yield
        finally:
            await app_container.memory.close()

    app = FastAPI(
        title="SupportMind API",
        description="CloudLedger AI Support Agent That Remembers (Hindsight + Groq)",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_id_and_logging_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())[:12]
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Unhandled error request_id=%s path=%s: %s", request_id, request.url.path, exc)
            return JSONResponse(
                status_code=500,
                content={"detail": "Internal server error", "request_id": request_id},
            )
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        response.headers["X-Request-Id"] = request_id
        logger.info(
            "request_id=%s method=%s path=%s status=%d duration_ms=%.1f",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response

    app.include_router(router)

    # Serve static SPA assets if present
    dist_dir = FRONTEND_DIR / "dist"
    static_root = dist_dir if dist_dir.exists() else FRONTEND_DIR
    if static_root.exists():
        assets_dir = (static_root / "assets") if (static_root / "assets").exists() else static_root
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/", include_in_schema=False)
        async def serve_spa():
            index_file = static_root / "index.html"
            if index_file.exists():
                return FileResponse(str(index_file))
            return {"message": "SupportMind API running. Frontend not built yet."}

        @app.get("/favicon.ico", include_in_schema=False)
        async def serve_favicon():
            svg_icon = static_root / "favicon.svg"
            if svg_icon.exists():
                return FileResponse(str(svg_icon), media_type="image/svg+xml")
            return JSONResponse(status_code=204, content=None)

    return app
