"""Límites de peticiones administrables (ADR-018, con el mecanismo de ADR-012).

Parte de ``UBW_RATE_LIMIT_API_PER_MINUTE``, ``UBW_RATE_LIMIT_ANONYMOUS_PER_MINUTE``,
``UBW_RATE_LIMIT_LOGIN_PER_MINUTE``, ``UBW_RATE_LIMIT_LOGIN_FAILURES`` y ``UBW_RATE_LIMIT_UPLOADS_PER_HOUR``; un admin
con ``sessions.manage`` los cambia desde la web (Administración › Sesiones) y se aplican sin reiniciar: el login los
lee de los ajustes efectivos y el middleware de :class:`app.core.ratelimit.RateLimitRules`.

Los rangos de la web acotan por los dos lados: por abajo, para que un valor demasiado bajo no deje a la SPA respondiendo
429 (carga cada pantalla con varias peticiones); por arriba, para que el login siga frenando la fuerza bruta.
``UBW_RATE_LIMIT_ENABLED`` no se administra desde la web: desactivar una defensa no se hace desde la propia aplicación.
"""

from __future__ import annotations

from typing import Annotated, Any, Final

from pydantic import Field, TypeAdapter
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import User
from app.domain.identity import audit
from app.domain.identity.audit import AuditAction, RequestContext
from app.domain.setting_groups import SettingGroup, SettingState

ApiPerMinute = Annotated[int, Field(ge=120, le=6000, description="Peticiones por minuto con sesión (por sesión)")]
AnonymousPerMinute = Annotated[int, Field(ge=60, le=3000, description="Peticiones por minuto sin sesión (por IP)")]
LoginPerMinute = Annotated[int, Field(ge=5, le=60, description="Intentos de inicio de sesión por minuto (por IP)")]
LoginFailures = Annotated[int, Field(ge=3, le=50, description="Inicios de sesión fallidos en 15 minutos (por IP)")]
UploadsPerHour = Annotated[int, Field(ge=10, le=1000, description="Subidas de ficheros por hora (por sesión)")]

RATE_LIMITS: Final = SettingGroup(
    "rate_limits",
    {
        "rate_limit_api_per_minute": TypeAdapter(ApiPerMinute),
        "rate_limit_anonymous_per_minute": TypeAdapter(AnonymousPerMinute),
        "rate_limit_login_per_minute": TypeAdapter(LoginPerMinute),
        "rate_limit_login_failures": TypeAdapter(LoginFailures),
        "rate_limit_uploads_per_hour": TypeAdapter(UploadsPerHour),
    },
)


def rate_limits_state(db: Session, settings: Settings) -> dict[str, SettingState]:
    """Estado de cada límite; ``settings`` son los de las variables."""
    return RATE_LIMITS.state(db, settings)


def update_rate_limits(
    db: Session, admin: User, changes: dict[str, Any], *, settings: Settings, ctx: RequestContext
) -> dict[str, SettingState]:
    """Guarda ``changes`` (``None`` = volver a la variable) y audita lo que cambia (``session.rate_limits_update``)."""
    after, diff = RATE_LIMITS.save(db, admin, changes, settings)
    if diff:
        audit.record(
            db, action=AuditAction.RATE_LIMITS_UPDATE, ctx=ctx, actor_id=admin.id, target_type="rate_limits",
            details={"changes": diff},
        )  # fmt: skip
    db.commit()
    return after
