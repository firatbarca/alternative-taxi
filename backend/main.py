"""FastAPI application factory with strict CORS, security headers, and generic error handling."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from backend.config import Settings, get_settings
from backend.dependencies import build_container
from backend.logging_config import configure_logging
from backend.routers import admin, health, markets, offers, preferences, route, watch, web
from shared.constants import APP_NAME, APP_VERSION

logger = logging.getLogger(__name__)


def create_app(settings_override: Settings | None = None) -> FastAPI:
    """Construct a configured, security-hardened FastAPI instance."""
    settings = settings_override if settings_override is not None else get_settings()
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        container = build_container(settings)
        application.state.container = container
        logger.info(
            "Started %s v%s in %s mode (offline=%s, markets=%d)",
            APP_NAME,
            APP_VERSION,
            settings.app_mode.value,
            settings.offline_mode,
            len(container.registry.list_markets()),
        )
        try:
            yield
        finally:
            await container.http_client.aclose()
            container.db.dispose()

    app = FastAPI(
        title="Alternative Taxi Global API",
        version=APP_VERSION,
        description=(
            "Security-hardened global ride-hailing & taxi comparison engine (Poland pilot)."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Watch-Token", "X-Admin-Token"],
    )

    @app.middleware("http")
    async def add_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(self)"
        if not request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        correlation_id = str(uuid.uuid4())
        logger.error(
            "Unhandled exception [%s] on %s %s: %s",
            correlation_id,
            request.method,
            request.url.path,
            type(exc).__name__,
            exc_info=True,
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": "An unexpected error occurred.",
                "correlation_id": correlation_id,
            },
        )

    if web.FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(web.FRONTEND_DIR)), name="static")
        app.include_router(web.router)

    app.include_router(health.router)
    app.include_router(markets.router)
    app.include_router(route.router)
    app.include_router(offers.router)
    app.include_router(preferences.router)
    app.include_router(watch.router)
    app.include_router(admin.router)
    return app


def get_asgi_app() -> FastAPI:
    return create_app()
