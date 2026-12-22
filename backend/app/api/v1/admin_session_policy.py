"""``/api/v1/admin/session-policy``: política de sesión y contraseñas administrable (permiso ``sessions.manage``,
ADR-018).

Usa los ajustes de las variables (``RawSettingsDep``): el valor por defecto de cada ajuste es el de su variable."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Context, DbSession, RawSettingsDep, SessionManager
from app.domain.identity import policy_settings
from app.domain.identity.policy_settings import (
    AbsoluteHours,
    IdleMinutes,
    LockoutMinutes,
    MaxAttempts,
    PasswordMinLength,
)
from app.domain.setting_groups import SettingState

router = APIRouter(prefix="/admin/session-policy", tags=["admin"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "No autenticado"},
    403: {"description": "Sin el permiso o CSRF no válido"},
}


class PolicySettingOut(BaseModel):
    value: int = Field(description="Valor que se aplica")
    default: int = Field(description="Valor de la variable UBW_* (el que se usa si no se cambia aquí)")
    overridden: bool = Field(description="Un admin lo cambió desde la web")


class SessionPolicyOut(BaseModel):
    session_idle_minutes: PolicySettingOut = Field(description="Minutos de inactividad que cierran la sesión")
    session_absolute_hours: PolicySettingOut = Field(
        description="Horas máximas de una sesión (se aplica a las sesiones que se inicien después del cambio)"
    )
    login_max_attempts: PolicySettingOut = Field(description="Intentos fallidos seguidos que bloquean la cuenta")
    login_lockout_minutes: PolicySettingOut = Field(description="Minutos de bloqueo temporal")
    password_min_length: PolicySettingOut = Field(
        description="Longitud mínima de contraseña (para contraseñas nuevas o cambiadas)"
    )


class SessionPolicyUpdate(BaseModel):
    """Un campo que no se envía no cambia; ``null`` vuelve al valor de su variable ``UBW_*``."""

    model_config = ConfigDict(extra="forbid")

    session_idle_minutes: IdleMinutes | None = None
    session_absolute_hours: AbsoluteHours | None = None
    login_max_attempts: MaxAttempts | None = None
    login_lockout_minutes: LockoutMinutes | None = None
    password_min_length: PasswordMinLength | None = None

    def changes(self) -> dict[str, Any]:
        return {key: getattr(self, key) for key in self.model_fields_set}


def _out(state: dict[str, SettingState]) -> SessionPolicyOut:
    return SessionPolicyOut.model_validate({key: vars(value) for key, value in state.items()})


@router.get("", response_model=SessionPolicyOut, summary="Política de sesión y contraseñas", responses=_ERRORS)
def get_session_policy(_: SessionManager, db: DbSession, settings: RawSettingsDep) -> SessionPolicyOut:
    """Cada ajuste con el valor que se aplica y el de su variable ``UBW_*``."""
    return _out(policy_settings.policy_state(db, settings))


@router.patch(
    "", response_model=SessionPolicyOut, summary="Cambiar la política de sesión y contraseñas",
    responses={**_ERRORS, 422: {"description": "Valor fuera de rango"}},
)  # fmt: skip
def update_session_policy(
    body: SessionPolicyUpdate, admin: SessionManager, db: DbSession, settings: RawSettingsDep, ctx: Context
) -> SessionPolicyOut:
    """Se aplica sin reiniciar. La inactividad, a todas las sesiones; la duración máxima, a las que se inicien después;
    la longitud mínima, a las contraseñas nuevas o cambiadas. Queda en la auditoría (``session.policy_update``)."""
    return _out(policy_settings.update_policy(db, admin, body.changes(), settings=settings, ctx=ctx))
