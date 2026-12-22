"""``/api/v1/operations``: catálogo de operaciones lanzables y sus parámetros."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession, SettingsDep, allow_token
from app.api.v1.schemas_projects import OperationOut, OperationParamOut
from app.domain.runs.limit_settings import effective_limits
from app.domain.runs.limits import idle_timeout, job_timeout
from app.domain.runs.operations import OPERATIONS

router = APIRouter(prefix="/operations", tags=["runs"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "No autenticado"}}


@router.get("", response_model=list[OperationOut], summary="Listar operaciones", responses=_401)
@allow_token("runs:read")
def list_operations(_: CurrentUser, db: DbSession, settings: SettingsDep) -> list[OperationOut]:
    """Operaciones que se pueden lanzar como ejecución; ``form=false`` se lanzan desde otra pantalla."""
    limits = effective_limits(db, settings)  # con los cambios de los admins (ADR-017)
    return [
        OperationOut(
            name=spec.name,
            title=spec.title,
            description=spec.description,
            params=[OperationParamOut.model_validate(p) for p in spec.params],
            form=spec.form,
            timeout_seconds=job_timeout(spec.name, limits),
            idle_timeout_seconds=idle_timeout(spec.name, limits),
        )
        for spec in OPERATIONS.values()
    ]
