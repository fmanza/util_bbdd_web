"""Límites de tiempo administrables (ADR-017, con el mecanismo de ADR-012).

El valor por defecto de cada límite sale de las variables ``UBW_JOB_TIMEOUT_SECONDS``,
``UBW_JOB_IDLE_TIMEOUT_SECONDS`` y ``UBW_JOB_TIMEOUT_OVERRIDES`` (y, por operación, del catálogo); un admin con
``runs.admin`` puede sobrescribirlo desde la web y se guarda en ``app_settings``. Los límites **efectivos** son una copia
de ``Settings`` con esas filas aplicadas, así que ``limits.job_timeout`` e ``idle_timeout`` no cambian. Se leen en cada
uso: la API y el worker ven los cambios sin reiniciar.

Precedencia de una operación: admin (por operación) > variable (por operación) > catálogo > límite general (admin >
variable).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Annotated, Any, Final, Literal

from pydantic import Field, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AppSetting, User
from app.domain.identity import audit
from app.domain.identity.audit import AuditAction, RequestContext
from app.domain.runs.operations import OPERATIONS

logger = logging.getLogger(__name__)

#: Rango de un límite máximo fijado desde la web: de 1 minuto a 7 días.
TimeoutSeconds = Annotated[int, Field(ge=60, le=7 * 24 * 3600, description="Segundos (de 1 min a 7 días)")]
#: Rango del límite por inactividad: hasta 24 h; ``0`` lo desactiva.
IdleSeconds = Annotated[int, Field(ge=0, le=24 * 3600, description="Segundos; 0 = desactivado")]

TIMEOUT_KEY: Final = "job_timeout_seconds"
IDLE_KEY: Final = "job_idle_timeout_seconds"
OPERATIONS_KEY: Final = "job_timeout_overrides"
LIMIT_KEYS: Final = (TIMEOUT_KEY, IDLE_KEY, OPERATIONS_KEY)

_TIMEOUT: Final[TypeAdapter[int]] = TypeAdapter(TimeoutSeconds)
_IDLE: Final[TypeAdapter[int]] = TypeAdapter(IdleSeconds)
_OPERATIONS: Final[TypeAdapter[dict[str, int]]] = TypeAdapter(dict[str, TimeoutSeconds])

DefaultSource = Literal["env", "catalog", "global"]


@dataclass(frozen=True)
class LimitState:
    """Valor que se aplica, el que se aplicaría sin el admin y si un admin lo cambió."""

    value: int
    default: int
    overridden: bool


@dataclass(frozen=True)
class OperationLimit:
    """Límite de una operación y de dónde sale su valor por defecto."""

    name: str
    value: int
    default: int
    default_source: DefaultSource
    overridden: bool
    idle_timeout: bool


@dataclass(frozen=True)
class LimitsState:
    timeout: LimitState
    idle_timeout: LimitState
    operations: list[OperationLimit]


def admin_values(db: Session) -> dict[str, Any]:
    """Límites guardados por un admin, validados con su rango; uno fuera de rango o de una operación retirada se ignora."""
    stored: dict[str, Any] = {}
    for row in db.scalars(select(AppSetting).where(AppSetting.key.in_(LIMIT_KEYS))):
        try:
            if row.key == TIMEOUT_KEY:
                stored[row.key] = _TIMEOUT.validate_python(row.value)
            elif row.key == IDLE_KEY:
                stored[row.key] = _IDLE.validate_python(row.value)
            else:
                values = _OPERATIONS.validate_python(row.value)
                stored[row.key] = {name: seconds for name, seconds in values.items() if name in OPERATIONS}
        except ValidationError:
            logger.warning("Límite de tiempo fuera de rango ignorado", extra={"key": row.key})
    return stored


def effective_limits(db: Session, settings: Settings) -> Settings:
    """``settings`` con los límites de los admins aplicados (por operación, encima de ``UBW_JOB_TIMEOUT_OVERRIDES``)."""
    stored = admin_values(db)
    update: dict[str, Any] = {
        OPERATIONS_KEY: {**settings.job_timeout_overrides, **stored.get(OPERATIONS_KEY, {})},
    }
    for key in (TIMEOUT_KEY, IDLE_KEY):
        if key in stored:
            update[key] = stored[key]
    return settings.model_copy(update=update)


def limits_state(db: Session, settings: Settings) -> LimitsState:
    """Estado de los límites generales y de cada operación del catálogo."""
    stored = admin_values(db)
    general = stored.get(TIMEOUT_KEY, settings.job_timeout_seconds)
    by_admin: dict[str, int] = stored.get(OPERATIONS_KEY, {})
    operations = []
    for spec in OPERATIONS.values():
        default_source: DefaultSource
        if spec.name in settings.job_timeout_overrides:
            default, default_source = settings.job_timeout_overrides[spec.name], "env"
        elif spec.timeout_seconds is not None:
            default, default_source = spec.timeout_seconds, "catalog"
        else:
            default, default_source = general, "global"
        operations.append(
            OperationLimit(
                name=spec.name,
                value=by_admin.get(spec.name, default),
                default=default,
                default_source=default_source,
                overridden=spec.name in by_admin,
                idle_timeout=spec.idle_timeout,
            )
        )
    return LimitsState(
        timeout=LimitState(general, settings.job_timeout_seconds, TIMEOUT_KEY in stored),
        idle_timeout=LimitState(
            stored.get(IDLE_KEY, settings.job_idle_timeout_seconds),
            settings.job_idle_timeout_seconds,
            IDLE_KEY in stored,
        ),
        operations=operations,
    )


def _store(db: Session, admin: User, key: str, value: Any) -> None:
    row = db.get(AppSetting, key)
    if value is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(AppSetting(key=key, value=value, updated_by=admin.id))
    else:
        row.value, row.updated_by = value, admin.id


def _snapshot(state: LimitsState) -> dict[str, tuple[int, tuple[int | None, bool]]]:
    """Por límite: (valor efectivo, lo que fijó el admin). Una operación cuenta como cambiada solo si cambia lo que fijó
    el admin para ella, no si hereda un cambio del límite general."""
    general = {"timeout": state.timeout, "idle_timeout": state.idle_timeout}
    snapshot: dict[str, tuple[int, tuple[int | None, bool]]] = {
        key: (s.value, (s.value, s.overridden)) for key, s in general.items()
    }
    snapshot.update(
        {f"operations.{o.name}": (o.value, (o.value if o.overridden else None, o.overridden)) for o in state.operations}
    )
    return snapshot


def update_limits(
    db: Session,
    admin: User,
    changes: dict[str, Any],
    *,
    settings: Settings,
    ctx: RequestContext,
) -> LimitsState:
    """Guarda ``changes`` (``timeout``, ``idle_timeout`` y ``operations``; ``None`` = volver al valor por defecto) y
    audita lo que cambia. Las operaciones que no se envían no cambian."""
    before = limits_state(db, settings)
    if "timeout" in changes:
        _store(db, admin, TIMEOUT_KEY, changes["timeout"])
    if "idle_timeout" in changes:
        _store(db, admin, IDLE_KEY, changes["idle_timeout"])
    if changes.get("operations"):
        current: dict[str, int] = dict(admin_values(db).get(OPERATIONS_KEY, {}))
        for name, seconds in changes["operations"].items():
            if seconds is None:
                current.pop(name, None)
            else:
                current[name] = seconds
        _store(db, admin, OPERATIONS_KEY, current or None)
    db.flush()
    after = limits_state(db, settings)
    old, new = _snapshot(before), _snapshot(after)
    diff = {key: {"from": old[key][0], "to": new[key][0]} for key in new if old[key][1] != new[key][1]}
    if diff:
        audit.record(
            db, action=AuditAction.RUN_LIMITS_UPDATE, ctx=ctx, actor_id=admin.id, target_type="run_limits",
            details={"changes": diff},
        )  # fmt: skip
    db.commit()
    return after
