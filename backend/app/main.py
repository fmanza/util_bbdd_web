"""Fábrica de la aplicación FastAPI: monta ``/api`` y sirve el build del frontend con *fallback* de SPA."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api import health, metrics
from app.api.upload_guard import UploadGuard
from app.api.v1 import router as v1_router
from app.core.config import Settings, get_settings
from app.core.errors import http_title, install_error_handlers, problem
from app.core.logging import configure_logging
from app.core.middleware import HttpMetrics, HttpMiddleware
from app.core.ratelimit import RateLimitRules, SlidingWindowLimiter
from app.core.security import require_secret_key
from app.domain.uploads.files import PARQUET_CHECK_PRELOAD
from app.integrations.util_bbdd import isolated

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Crea la aplicación.

    Args:
        settings: Ajustes a usar; por defecto, los del entorno.

    Returns:
        Aplicación con ``/api/health``, ``/api/v1``, ``/metrics`` y, si existe ``static_dir``, la SPA; con el
        middleware de ``request_id``, cabeceras de seguridad, rate limiting y métricas.

    Raises:
        MissingSecretKeyError: Producción sin ``UBW_APP_SECRET_KEY``.
    """
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    require_secret_key(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # Al arrancar uvicorn, no al importar: el servidor forkserver de las tareas aisladas hereda este entorno.
        method = isolated.configure(settings.isolated_start_method, PARQUET_CHECK_PRELOAD)
        logger.info("Tareas aisladas de util_bbdd preparadas", extra={"start_method": method})
        yield

    app = FastAPI(
        title="util_bbdd_web",
        lifespan=lifespan,
        version=__version__,
        # En producción no se publica el esquema (ASVS 14.3): el contrato está en openapi/openapi.json.
        openapi_url="/api/openapi.json" if settings.environment != "production" else None,
        docs_url="/api/docs" if settings.environment != "production" else None,
        redoc_url=None,
    )
    install_error_handlers(app)
    limiter = SlidingWindowLimiter()
    rate_limit_rules = RateLimitRules(settings)  # las variables; los cambios de los admins llegan con SettingsDep
    http_metrics = HttpMetrics()
    app.state.limiter = limiter
    app.state.rate_limit_rules = rate_limit_rules
    app.state.http_metrics = http_metrics
    metrics.register_collectors(http_metrics.registry)
    # Por dentro de HttpMiddleware: sus 401/413 también llevan request_id, cabeceras, métricas y rate limit.
    app.add_middleware(UploadGuard)
    app.add_middleware(HttpMiddleware, settings=settings, limiter=limiter, rules=rate_limit_rules, metrics=http_metrics)
    app.include_router(metrics.router)

    api = APIRouter(prefix="/api")
    api.include_router(health.router)
    api.include_router(v1_router)
    app.include_router(api)

    _mount_spa(app, settings.static_dir)
    return app


def _mount_spa(app: FastAPI, static_dir: Path) -> None:
    """Sirve ``static_dir`` y devuelve ``index.html`` en rutas del cliente; ``/api/*`` desconocido da 404."""
    index = static_dir / "index.html"
    if not index.is_file():
        return
    assets = static_dir / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")
    root = static_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False, response_model=None)
    def spa(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            return problem(404, http_title(404), code="http_404")
        candidate = (root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return FileResponse(index)
