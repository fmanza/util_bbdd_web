"""``/api/v1/projects/{project_id}/presets``: ejecuciones guardadas del proyecto (M2).

Ver: miembros (``viewer``). Guardar, cambiar y borrar: ``editor``. Lanzar una (``POST …/presets/{id}/runs``) está en
``runs.py``, junto al resto de lanzamientos.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, status

from app.api.deps import Context, CurrentUser, DbSession, allow_token
from app.api.v1.schemas_presets import PresetCreate, PresetOut, PresetUpdate
from app.domain.projects.service import get_membership
from app.domain.runs import presets
from app.domain.runs.presets import PresetView

project_router = APIRouter(prefix="/projects", tags=["presets"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "No autenticado"}}
_403: dict[int | str, dict[str, Any]] = {403: {"description": "Rol inferior a editor o CSRF no válido"}}
_404: dict[int | str, dict[str, Any]] = {404: {"description": "No existe o no eres miembro del proyecto"}}
_409: dict[int | str, dict[str, Any]] = {409: {"description": "Nombre repetido en el proyecto"}}
_422: dict[int | str, dict[str, Any]] = {
    422: {"description": "Operación sin formulario (escrituras en destino) o parámetros no válidos"}
}


def preset_out(view: PresetView) -> PresetOut:
    preset = view.preset
    return PresetOut(
        id=preset.id,
        name=preset.name,
        operation=preset.operation,
        params=preset.params,
        valid=view.valid,
        invalid_reason=view.problem.render() if view.problem else None,
        created_by=preset.creator.username if preset.creator else None,
        created_at=preset.created_at,
        updated_at=preset.updated_at,
    )


@project_router.get(
    "/{project_id}/presets", response_model=list[PresetOut], summary="Ejecuciones guardadas",
    responses={**_401, **_404},
)  # fmt: skip
@allow_token("runs:read")
def list_presets(project_id: int, user: CurrentUser, db: DbSession) -> list[PresetOut]:
    """Por nombre, con su validez: una que ya no valida (alias retirado, parámetros de otra versión) no se lanza."""
    membership = get_membership(db, user, project_id)
    return [preset_out(view) for view in presets.list_presets(db, membership)]


@project_router.post(
    "/{project_id}/presets", response_model=PresetOut, status_code=status.HTTP_201_CREATED,
    summary="Guardar una ejecución", responses={**_401, **_403, **_404, **_409, **_422},
)  # fmt: skip
def create_preset(project_id: int, body: PresetCreate, user: CurrentUser, db: DbSession, ctx: Context) -> PresetOut:
    """Desde el formulario (``operation`` + ``params``) o desde una ejecución del proyecto (``from_run``)."""
    membership = get_membership(db, user, project_id)
    view = presets.create_preset(
        db, user, membership, name=body.name, operation=body.operation, params=body.params, from_run=body.from_run,
        ctx=ctx,
    )  # fmt: skip
    return preset_out(view)


@project_router.patch(
    "/{project_id}/presets/{preset_id}", response_model=PresetOut, summary="Cambiar una ejecución guardada",
    responses={**_401, **_403, **_404, **_409, **_422},
)  # fmt: skip
def update_preset(
    project_id: int, preset_id: int, body: PresetUpdate, user: CurrentUser, db: DbSession, ctx: Context
) -> PresetOut:
    """Nombre y/o parámetros (se validan de nuevo)."""
    membership = get_membership(db, user, project_id)
    preset = presets.get_preset(db, membership, preset_id)
    return preset_out(presets.update_preset(db, user, membership, preset, changes=body.changes(), ctx=ctx))


@project_router.delete(
    "/{project_id}/presets/{preset_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Borrar una ejecución guardada", responses={**_401, **_403, **_404},
)  # fmt: skip
def delete_preset(project_id: int, preset_id: int, user: CurrentUser, db: DbSession, ctx: Context) -> None:
    """Las ejecuciones que lanzó se conservan."""
    membership = get_membership(db, user, project_id)
    presets.delete_preset(db, user, membership, presets.get_preset(db, membership, preset_id), ctx=ctx)
