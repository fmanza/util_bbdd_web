"""``/api/v1/admin/run-limits``: límites de las ejecuciones administrables (permiso ``runs.admin``): tiempo (ADR-017),
capacidad y memoria por job, y límites del explorador y de las pruebas de conexión (ADR-018).

Usa los ajustes de las variables (``RawSettingsDep``): el valor por defecto de cada límite es el de su variable."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

from app.api.deps import Context, DbSession, RawSettingsDep, RunsAdmin
from app.core import memory
from app.domain.explorer.limit_settings import ConnectionTestTimeout, MetadataTimeout, QueryMaxRows, QueryTimeout
from app.domain.runs import limit_settings
from app.domain.runs.limit_settings import (
    DefaultSource,
    GraphWorkers,
    IdleSeconds,
    LimitsState,
    MemoryLimitMb,
    QueuedPerUser,
    TimeoutSeconds,
    WorkerConcurrency,
)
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


class FloatLimitOut(BaseModel):
    value: float = Field(description="Valor que se aplica")
    default: float = Field(description="Valor de la variable UBW_* (el que se usa si no se cambia aquí)")
    overridden: bool = Field(description="Un admin lo cambió desde la web")


class CapacityOut(BaseModel):
    """Capacidad de las ejecuciones (ADR-018)."""

    worker_concurrency: LimitOut = Field(description="Jobs simultáneos del worker (UBW_WORKER_CONCURRENCY)")
    max_queued_per_user: LimitOut = Field(description="Ejecuciones en cola o en curso por usuario")
    graph_workers: LimitOut = Field(description="Procesos dot simultáneos de cada grafo o documentación")
    job_memory_limit_mb: LimitOut = Field(description="Memoria máxima de un job en MB; 0 = sin tope")


class ExplorerLimitsOut(BaseModel):
    """Límites del explorador y de las pruebas de conexión (ADR-018)."""

    query_timeout_seconds: FloatLimitOut
    query_max_rows: LimitOut
    metadata_timeout_seconds: FloatLimitOut
    connection_test_timeout: FloatLimitOut


class RunLimitsOut(BaseModel):
    timeout: LimitOut = Field(description="Límite general (operaciones sin límite propio)")
    idle_timeout: LimitOut = Field(description="Inactividad de las operaciones que avisan objeto a objeto; 0 = no")
    operations: list[OperationLimitOut]
    capacity: CapacityOut
    explorer: ExplorerLimitsOut
    memory_supported: bool = Field(
        description="El servidor puede medir la memoria de los jobs (Linux con /proc); sin ello el tope no se aplica"
    )


class _Partial(BaseModel):
    """Un campo que no se envía no cambia; ``null`` vuelve al valor de su variable."""

    model_config = ConfigDict(extra="forbid")

    def changes(self) -> dict[str, Any]:
        return {key: getattr(self, key) for key in self.model_fields_set}


class CapacityUpdate(_Partial):
    worker_concurrency: WorkerConcurrency | None = None
    max_queued_per_user: QueuedPerUser | None = None
    graph_workers: GraphWorkers | None = None
    job_memory_limit_mb: MemoryLimitMb | None = None


class ExplorerLimitsUpdate(_Partial):
    query_timeout_seconds: QueryTimeout | None = None
    query_max_rows: QueryMaxRows | None = None
    metadata_timeout_seconds: MetadataTimeout | None = None
    connection_test_timeout: ConnectionTestTimeout | None = None


class RunLimitsUpdate(BaseModel):
    """Un campo que no se envía no cambia; ``null`` vuelve al valor por defecto. En ``operations``, solo cambian las
    operaciones incluidas."""

    model_config = ConfigDict(extra="forbid")

    timeout: TimeoutSeconds | None = None
    idle_timeout: IdleSeconds | None = None
    operations: dict[Annotated[str, Field(max_length=32)], TimeoutSeconds | None] | None = None
    capacity: CapacityUpdate | None = None
    explorer: ExplorerLimitsUpdate | None = None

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
        changes: dict[str, Any] = {key: getattr(self, key) for key in self.model_fields_set}
        for group in ("capacity", "explorer"):
            if group in changes:
                value = changes[group]
                changes[group] = value.changes() if value is not None else {}
        return changes


def _out(state: LimitsState) -> RunLimitsOut:
    return RunLimitsOut.model_validate(
        {
            "timeout": vars(state.timeout),
            "idle_timeout": vars(state.idle_timeout),
            "operations": [vars(o) for o in state.operations],
            "capacity": {key: vars(value) for key, value in state.capacity.items()},
            "explorer": {key: vars(value) for key, value in state.explorer.items()},
            "memory_supported": memory.supported(),
        }
    )


@router.get("", response_model=RunLimitsOut, summary="Límites de las ejecuciones", responses=_ERRORS)
def get_run_limits(_: RunsAdmin, db: DbSession, settings: RawSettingsDep) -> RunLimitsOut:
    """Límites de tiempo (general, de inactividad y de cada operación), capacidad y límites del explorador, con el
    valor que se aplica y el que se aplicaría sin cambiarlo aquí."""
    return _out(limit_settings.limits_state(db, settings))


@router.patch(
    "", response_model=RunLimitsOut, summary="Cambiar los límites de las ejecuciones",
    responses={**_ERRORS, 422: {"description": "Valor fuera de rango u operación desconocida"}},
)  # fmt: skip
def update_run_limits(
    body: RunLimitsUpdate, admin: RunsAdmin, db: DbSession, settings: RawSettingsDep, ctx: Context
) -> RunLimitsOut:
    """Se aplica sin reiniciar: a las ejecuciones en curso en la siguiente vuelta del worker y a las nuevas al lanzarlas.
    Bajar los jobs simultáneos no detiene los que ya corren. Queda en la auditoría (``run.limits_update``)."""
    return _out(limit_settings.update_limits(db, admin, body.changes(), settings=settings, ctx=ctx))
