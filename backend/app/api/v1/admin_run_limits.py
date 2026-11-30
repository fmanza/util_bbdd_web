"""``/api/v1/admin/run-limits``: límites de tiempo de las ejecuciones administrables (permiso ``runs.admin``, ADR-017)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

from app.api.deps import Context, DbSession, RunsAdmin, SettingsDep
from app.domain.runs import limit_settings
from app.domain.runs.limit_settings import DefaultSource, IdleSeconds, LimitsState, TimeoutSeconds
from app.domain.runs.operations import OPERATIONS

router = APIRouter(prefix="/admin/run-limits", tags=["admin"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "No autenticado"},
    403: {"description": "Sin el permiso o CSRF no válido"},
}


class LimitOut(BaseModel):
    value: int = Field(description="Segundos que se aplican")
    default: int = Field(description="Segundos de la variable UBW_* (los que se usan si no se cambia aquí)")
    overridden: bool = Field(description="Un admin lo cambió desde la web")


class OperationLimitOut(BaseModel):
    name: str
    value: int = Field(description="Segundos que se aplican")
    default: int = Field(description="Segundos que se aplicarían sin el cambio del admin")
    default_source: DefaultSource = Field(
        description="De dónde sale el valor por defecto: UBW_JOB_TIMEOUT_OVERRIDES, el catálogo o el límite general"
    )
    overridden: bool
    idle_timeout: bool = Field(description="Se detiene también por inactividad")


class RunLimitsOut(BaseModel):
    timeout: LimitOut = Field(description="Límite general (operaciones sin límite propio)")
    idle_timeout: LimitOut = Field(description="Inactividad de las operaciones que avisan objeto a objeto; 0 = no")
    operations: list[OperationLimitOut]


class RunLimitsUpdate(BaseModel):
    """Un campo que no se envía no cambia; ``null`` vuelve al valor por defecto. En ``operations``, solo cambian las
    operaciones incluidas."""

    model_config = ConfigDict(extra="forbid")

    timeout: TimeoutSeconds | None = None
    idle_timeout: IdleSeconds | None = None
    operations: dict[Annotated[str, Field(max_length=32)], TimeoutSeconds | None] | None = None

    @field_validator("operations")
    @classmethod
    def _known(cls, value: dict[str, int | None] | None) -> dict[str, int | None] | None:
        unknown = sorted(set(value or {}) - set(OPERATIONS))
        if unknown:
            raise PydanticCustomError(
                "api.unknown_operations", "api.unknown_operations", {"operations": ", ".join(unknown)}
            )
        return value

    def changes(self) -> dict[str, Any]:
        return {key: getattr(self, key) for key in self.model_fields_set}


def _out(state: LimitsState) -> RunLimitsOut:
    return RunLimitsOut.model_validate(
        {
            "timeout": vars(state.timeout),
            "idle_timeout": vars(state.idle_timeout),
            "operations": [vars(o) for o in state.operations],
        }
    )


@router.get("", response_model=RunLimitsOut, summary="Límites de tiempo de las ejecuciones", responses=_ERRORS)
def get_run_limits(_: RunsAdmin, db: DbSession, settings: SettingsDep) -> RunLimitsOut:
    """Límite general, de inactividad y de cada operación, con el valor que se aplica y el que se aplicaría sin
    cambiarlo aquí."""
    return _out(limit_settings.limits_state(db, settings))


@router.patch(
    "", response_model=RunLimitsOut, summary="Cambiar los límites de tiempo de las ejecuciones",
    responses={**_ERRORS, 422: {"description": "Valor fuera de rango u operación desconocida"}},
)  # fmt: skip
def update_run_limits(
    body: RunLimitsUpdate, admin: RunsAdmin, db: DbSession, settings: SettingsDep, ctx: Context
) -> RunLimitsOut:
    """Se aplica sin reiniciar: a las ejecuciones en curso en la siguiente vuelta del worker y a las nuevas al lanzarlas.
    Queda en la auditoría (``run.limits_update``)."""
    return _out(limit_settings.update_limits(db, admin, body.changes(), settings=settings, ctx=ctx))
