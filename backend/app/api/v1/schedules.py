"""``/api/v1/projects/{project_id}/schedules``: ejecuciones programadas del proyecto (M3).

Ver: miembros (``viewer``). Programar, cambiar y quitar: ``editor``. Las lanza el worker
(:func:`app.domain.runs.schedules.fire_due`).
"""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, status

from app.api.deps import Context, CurrentUser, DbSession
from app.api.v1.schemas_schedules import ScheduleCreate, ScheduleKind, ScheduleOut, ScheduleSpec, ScheduleUpdate
from app.db.models import RunSchedule
from app.domain.projects.service import get_membership
from app.domain.runs import schedules
from app.i18n import Msg

project_router = APIRouter(prefix="/projects", tags=["schedules"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "No autenticado"}}
_403: dict[int | str, dict[str, Any]] = {403: {"description": "Rol inferior a editor o CSRF no válido"}}
_404: dict[int | str, dict[str, Any]] = {404: {"description": "No existe o no eres miembro del proyecto"}}
_409: dict[int | str, dict[str, Any]] = {409: {"description": "La ejecución guardada ya está programada"}}
_422: dict[int | str, dict[str, Any]] = {422: {"description": "Periodicidad o zona horaria no válidas"}}


def _spec(body: ScheduleSpec) -> schedules.Spec:
    return schedules.Spec(body.kind, body.time, body.timezone, body.weekday, body.day)


def _out(row: RunSchedule) -> ScheduleOut:
    return ScheduleOut(
        id=row.id,
        preset_id=row.preset_id,
        spec=ScheduleSpec(
            kind=cast(ScheduleKind, row.kind), time=row.time, timezone=row.timezone, weekday=row.weekday, day=row.day
        ),
        enabled=row.enabled,
        owner=row.owner.username,
        next_run_at=row.next_run_at,
        last_run_at=row.last_run_at,
        last_run_id=row.last_run_id,
        last_error=Msg.from_dict(row.last_error).render() if row.last_error else None,
        consecutive_failures=row.consecutive_failures,
    )


@project_router.get(
    "/{project_id}/schedules", response_model=list[ScheduleOut], summary="Ejecuciones programadas",
    responses={**_401, **_404},
)  # fmt: skip
def list_schedules(project_id: int, user: CurrentUser, db: DbSession) -> list[ScheduleOut]:
    """Con su próximo lanzamiento y el resultado del último."""
    membership = get_membership(db, user, project_id)
    return [_out(row) for row in schedules.list_schedules(db, membership)]


@project_router.post(
    "/{project_id}/schedules", response_model=ScheduleOut, status_code=status.HTTP_201_CREATED,
    summary="Programar una ejecución guardada", responses={**_401, **_403, **_404, **_409, **_422},
)  # fmt: skip
def create_schedule(
    project_id: int, body: ScheduleCreate, user: CurrentUser, db: DbSession, ctx: Context
) -> ScheduleOut:
    """Una por ejecución guardada; se lanza en nombre de quien la programa."""
    membership = get_membership(db, user, project_id)
    return _out(
        schedules.create_schedule(
            db, user, membership, preset_id=body.preset_id, spec=_spec(body.spec), enabled=body.enabled, ctx=ctx
        )
    )


@project_router.patch(
    "/{project_id}/schedules/{schedule_id}", response_model=ScheduleOut, summary="Cambiar una programación",
    responses={**_401, **_403, **_404, **_422},
)  # fmt: skip
def update_schedule(
    project_id: int, schedule_id: int, body: ScheduleUpdate, user: CurrentUser, db: DbSession, ctx: Context
) -> ScheduleOut:
    """Periodicidad y/o activación; pone a cero los fallos y pasa a lanzarse en nombre de quien la cambia."""
    membership = get_membership(db, user, project_id)
    row = schedules.get_schedule(db, membership, schedule_id)
    spec = _spec(body.spec) if body.spec else None
    return _out(schedules.update_schedule(db, user, membership, row, spec=spec, enabled=body.enabled, ctx=ctx))


@project_router.delete(
    "/{project_id}/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT,
    summary="Quitar una programación", responses={**_401, **_403, **_404},
)  # fmt: skip
def delete_schedule(project_id: int, schedule_id: int, user: CurrentUser, db: DbSession, ctx: Context) -> None:
    """La ejecución guardada y las que lanzó se conservan."""
    membership = get_membership(db, user, project_id)
    schedules.delete_schedule(db, user, membership, schedules.get_schedule(db, membership, schedule_id), ctx=ctx)
