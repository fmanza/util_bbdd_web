"""Política de sesión y contraseñas administrable (ADR-018, con el mecanismo de ADR-012).

Parte de ``UBW_SESSION_IDLE_MINUTES``, ``UBW_SESSION_ABSOLUTE_HOURS``, ``UBW_LOGIN_MAX_ATTEMPTS``,
``UBW_LOGIN_LOCKOUT_MINUTES`` y ``UBW_PASSWORD_MIN_LENGTH``; un admin con ``sessions.manage`` la cambia desde la web
(Administración › Sesiones) y se aplica sin reiniciar. Los rangos de la web son más estrictos que los de las variables
donde ASVS nivel 2 lo pide: contraseña de 12 caracteres como mínimo (2.1.1) y bloqueo tras 3 a 20 intentos.

La caducidad absoluta se fija al iniciar sesión: cambiarla afecta a las sesiones nuevas. La de inactividad se evalúa en
cada petición y afecta también a las abiertas.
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

IdleMinutes = Annotated[int, Field(ge=5, le=24 * 60, description="Minutos de inactividad que cierran la sesión")]
AbsoluteHours = Annotated[int, Field(ge=1, le=24 * 30, description="Horas máximas de una sesión desde que se inicia")]
MaxAttempts = Annotated[int, Field(ge=3, le=20, description="Intentos fallidos seguidos que bloquean la cuenta")]
LockoutMinutes = Annotated[int, Field(ge=1, le=24 * 60, description="Minutos de bloqueo temporal")]
PasswordMinLength = Annotated[int, Field(ge=12, le=128, description="Longitud mínima de contraseña (ASVS 2.1.1)")]

POLICY: Final = SettingGroup(
    "session_policy",
    {
        "session_idle_minutes": TypeAdapter(IdleMinutes),
        "session_absolute_hours": TypeAdapter(AbsoluteHours),
        "login_max_attempts": TypeAdapter(MaxAttempts),
        "login_lockout_minutes": TypeAdapter(LockoutMinutes),
        "password_min_length": TypeAdapter(PasswordMinLength),
    },
)


def policy_state(db: Session, settings: Settings) -> dict[str, SettingState]:
    """Estado de cada ajuste; ``settings`` son los de las variables."""
    return POLICY.state(db, settings)


def update_policy(
    db: Session, admin: User, changes: dict[str, Any], *, settings: Settings, ctx: RequestContext
) -> dict[str, SettingState]:
    """Guarda ``changes`` (``None`` = volver a la variable) y audita lo que cambia (``session.policy_update``)."""
    after, diff = POLICY.save(db, admin, changes, settings)
    if diff:
        audit.record(
            db, action=AuditAction.SESSION_POLICY_UPDATE, ctx=ctx, actor_id=admin.id, target_type="session_policy",
            details={"changes": diff},
        )  # fmt: skip
    db.commit()
    return after
