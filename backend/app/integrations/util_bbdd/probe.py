"""Prueba de conexión y readiness en un subproceso con timeout (ADR-002, Fase 2).

Usa :func:`isolated.run_isolated`: los ``conn_params`` (con la contraseña) viajan por la tubería, el hijo no
registra nada y al padre solo vuelve un código de error y el tipo de la excepción, nunca su mensaje.

La prueba hace ``ping()`` (util_bbdd 4.6.0, GAPS G13; también en HSQLDB, sin SQLAlchemy). La versión del servidor es la
numérica de ``get_server_version_info()`` (util_bbdd 5.0.0, G43: completa en Oracle y sin sufijos de distribución,
la misma que daba SQLAlchemy en los motores del bench) o, si no empieza por un número, el texto de
``get_server_version()``, recortado.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from app.integrations.util_bbdd.isolated import TaskResult, run_isolated

ErrorCode = Literal["driver_missing", "invalid_config", "connection_failed", "timeout", "unknown"]
MAX_SERVER_VERSION = 200

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProbeError:
    """Fallo saneado: ``code`` para el usuario y ``exc_type`` solo para el log."""

    code: ErrorCode
    exc_type: str


@dataclass(frozen=True)
class ConnectionCheck:
    """Resultado de una prueba de conexión."""

    ok: bool
    duration_ms: int
    server_version: str | None
    error: ProbeError | None


@dataclass(frozen=True)
class ReadinessFinding:
    """Hallazgo de ``EngineReadinessAdvisor`` (util_bbdd 8.0.0: ``code``, ``check``, ``category`` y ``purposes``)."""

    level: str
    param: str
    current: str
    recommendation: str
    code: str
    check: str
    category: str
    purposes: tuple[str, ...]


@dataclass(frozen=True)
class ReadinessResult:
    """Informe de readiness (``EngineReadinessReport``) o el error que impidió obtenerlo."""

    supported: bool
    dynamic: bool
    reason: str | None
    detail: str | None
    checked_at: datetime | None
    findings: tuple[ReadinessFinding, ...]
    error: ProbeError | None


def _server_version(manager: Any) -> str | None:
    """Versión del servidor: la numérica de util_bbdd o, si no la hay, su texto (recortado). Es informativa: su fallo
    no invalida la prueba."""
    try:
        info = manager.get_server_version_info()
        if info:
            return ".".join(str(part) for part in info)
        version = manager.get_server_version()
    except Exception:
        return None
    return str(version)[:MAX_SERVER_VERSION] if version else None


def test_task(db_type: str, conn_params: dict[str, Any]) -> dict[str, Any]:
    """Tarea del subproceso: ``ping()`` y versión del servidor."""
    from util_bbdd import SyncDatabaseManager

    with SyncDatabaseManager(db_type, conn_params, use_pool=False) as manager:
        manager.ping()
        return {"server_version": _server_version(manager)}


def readiness_task(db_type: str, conn_params: dict[str, Any], locale: str = "es") -> dict[str, Any]:
    """Tarea del subproceso: ``get_engine_readiness(locale=…)`` (util_bbdd 8.0.0, G80/G81)."""
    from util_bbdd import SyncDatabaseManager

    with SyncDatabaseManager(db_type, conn_params, use_pool=False) as manager:
        report = manager.get_engine_readiness(locale=locale)
        return {
            "supported": report.supported,
            "dynamic": report.dynamic,
            "reason": report.error_code,  # código estable READINESS_*
            "detail": report.error,  # su texto en ``locale``: solo el tipo de la excepción, sin datos del servidor
            "checked_at": report.checked_at,
            "findings": [
                (
                    f.level,
                    f.param,
                    str(f.current),
                    str(f.recommendation),
                    f.code,
                    f.check,
                    f.category,
                    tuple(sorted(f.purposes)),
                )
                for f in report.findings
            ],
        }


def _error(result: TaskResult) -> ProbeError | None:
    if result.error is None:
        return None
    code = result.error.code if result.error.code in _PROBE_CODES else "unknown"
    return ProbeError(code=code, exc_type=result.error.exc_type)  # type: ignore[arg-type]


_PROBE_CODES = frozenset({"driver_missing", "invalid_config", "connection_failed", "timeout", "unknown"})


def _finding(raw: Sequence[Any]) -> ReadinessFinding:
    level, param, current, recommendation, code, check, category, purposes = raw
    return ReadinessFinding(
        level=level,
        param=param,
        current=current,
        recommendation=recommendation,
        code=code,
        check=check,
        category=category,
        purposes=tuple(purposes),
    )


def check_connection(db_type: str, conn_params: dict[str, Any], *, timeout: float) -> ConnectionCheck:
    """Conecta con ``SyncDatabaseManager(db_type, conn_params, use_pool=False)`` y lee la versión del servidor."""
    result = run_isolated(f"{__name__}:test_task", {"db_type": db_type, "conn_params": conn_params}, timeout=timeout)
    value = result.value or {}
    return ConnectionCheck(
        ok=result.ok,
        duration_ms=result.duration_ms,
        server_version=value.get("server_version"),
        error=_error(result),
    )


def engine_readiness(
    db_type: str, conn_params: dict[str, Any], *, timeout: float, locale: str = "es"
) -> ReadinessResult:
    """``SyncDatabaseManager.get_engine_readiness(locale=…)`` en el subproceso."""
    result = run_isolated(
        f"{__name__}:readiness_task",
        {"db_type": db_type, "conn_params": conn_params, "locale": locale},
        timeout=timeout,
    )
    value = result.value or {}
    return ReadinessResult(
        supported=bool(value.get("supported", False)),
        dynamic=bool(value.get("dynamic", False)),
        reason=value.get("reason"),
        detail=value.get("detail"),
        checked_at=value.get("checked_at"),
        findings=tuple(_finding(f) for f in value.get("findings", [])),
        error=_error(result),
    )
