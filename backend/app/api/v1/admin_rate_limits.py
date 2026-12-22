"""``/api/v1/admin/rate-limits``: límites de peticiones administrables (permiso ``sessions.manage``, ADR-018).

Usa los ajustes de las variables (``RawSettingsDep``): el valor por defecto de cada límite es el de su variable. Tras
guardar, actualiza en el acto las reglas del middleware de este proceso; el resto de procesos las toman en su siguiente
petición que calcule los ajustes efectivos.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Context, DbSession, RawSettingsDep, SessionManager
from app.core.ratelimit import RateLimitRules
from app.domain import ratelimit_settings
from app.domain.admin_settings import effective
from app.domain.ratelimit_settings import (
    AnonymousPerMinute,
    ApiPerMinute,
    LoginFailures,
    LoginPerMinute,
    UploadsPerHour,
)
from app.domain.setting_groups import SettingState

router = APIRouter(prefix="/admin/rate-limits", tags=["admin"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "No autenticado"},
    403: {"description": "Sin el permiso o CSRF no válido"},
}


class RateLimitSettingOut(BaseModel):
    value: int = Field(description="Valor que se aplica")
    default: int = Field(description="Valor de la variable UBW_* (el que se usa si no se cambia aquí)")
    overridden: bool = Field(description="Un admin lo cambió desde la web")


class RateLimitsOut(BaseModel):
    enabled: bool = Field(
        description="UBW_RATE_LIMIT_ENABLED: si es false, ningún límite se aplica (no se cambia desde la web)"
    )
    rate_limit_api_per_minute: RateLimitSettingOut = Field(description="Peticiones por minuto con sesión (por sesión)")
    rate_limit_anonymous_per_minute: RateLimitSettingOut = Field(
        description="Peticiones por minuto sin sesión (por IP)"
    )
    rate_limit_login_per_minute: RateLimitSettingOut = Field(
        description="Intentos de inicio de sesión por minuto (por IP)"
    )
    rate_limit_login_failures: RateLimitSettingOut = Field(
        description="Inicios de sesión fallidos en 15 minutos antes de responder 429 (por IP)"
    )
    rate_limit_uploads_per_hour: RateLimitSettingOut = Field(description="Subidas de ficheros por hora (por sesión)")


class RateLimitsUpdate(BaseModel):
    """Un campo que no se envía no cambia; ``null`` vuelve al valor de su variable ``UBW_*``."""

    model_config = ConfigDict(extra="forbid")

    rate_limit_api_per_minute: ApiPerMinute | None = None
    rate_limit_anonymous_per_minute: AnonymousPerMinute | None = None
    rate_limit_login_per_minute: LoginPerMinute | None = None
    rate_limit_login_failures: LoginFailures | None = None
    rate_limit_uploads_per_hour: UploadsPerHour | None = None

    def changes(self) -> dict[str, Any]:
        return {key: getattr(self, key) for key in self.model_fields_set}


def _out(state: dict[str, SettingState], enabled: bool) -> RateLimitsOut:
    return RateLimitsOut.model_validate({"enabled": enabled, **{key: vars(value) for key, value in state.items()}})


@router.get("", response_model=RateLimitsOut, summary="Límites de peticiones", responses=_ERRORS)
def get_rate_limits(_: SessionManager, db: DbSession, settings: RawSettingsDep) -> RateLimitsOut:
    """Cada límite con el valor que se aplica y el de su variable ``UBW_*``."""
    return _out(ratelimit_settings.rate_limits_state(db, settings), settings.rate_limit_enabled)


@router.patch(
    "", response_model=RateLimitsOut, summary="Cambiar los límites de peticiones",
    responses={**_ERRORS, 422: {"description": "Valor fuera de rango"}},
)  # fmt: skip
def update_rate_limits(
    body: RateLimitsUpdate,
    request: Request,
    admin: SessionManager,
    db: DbSession,
    settings: RawSettingsDep,
    ctx: Context,
) -> RateLimitsOut:
    """Se aplica sin reiniciar, también a las sesiones abiertas. Queda en la auditoría (``session.rate_limits_update``)."""
    state = ratelimit_settings.update_rate_limits(db, admin, body.changes(), settings=settings, ctx=ctx)
    rules: RateLimitRules | None = getattr(request.app.state, "rate_limit_rules", None)
    if rules is not None:
        rules.update(effective(db, settings))
    return _out(state, settings.rate_limit_enabled)
