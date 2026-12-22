"""Ejecuciones guardadas por proyecto (M2 de las mejoras opcionales; sesión ``2026-12-22-mejoras-opcionales``).

Una ejecución guardada es una operación con sus parámetros y un nombre, para lanzarla otra vez sin rellenar el
formulario. Solo se admiten operaciones con formulario (``OperationSpec.form``): las escrituras en una BD destino
(``migrate_apply``, ``dump_apply``, ``dump_restore``, ``bulk_apply``) y ``bulk_preview`` exigen cada vez su vista
previa y su confirmación (regla 6, decisión D-3).

Los parámetros se validan con ``validate_params`` al guardar y otra vez al lanzar, porque una versión nueva o un alias
de conexión retirado del proyecto pueden invalidarlos: entonces la ejecución guardada queda marcada como no válida con
el motivo y no se lanza, pero nunca se reescribe sola. Lanzar pasa por :func:`app.domain.runs.service.enqueue`, con
las mismas reglas que una ejecución manual (rol ``editor``, cuota, cola, reglas de cada operación).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import Run, RunPreset, User
from app.domain.identity import audit
from app.domain.identity.audit import AuditAction, RequestContext
from app.domain.projects.errors import ProjectForbiddenError
from app.domain.projects.service import Membership, get_project_connection
from app.domain.runs import service
from app.domain.runs.errors import (
    PresetConflictError,
    PresetNotFoundError,
    PresetOperationError,
    RunNotFoundError,
    RunParamsError,
)
from app.domain.runs.operations import OperationSpec, get_operation, validate_params
from app.i18n import Msg


@dataclass(frozen=True)
class PresetView:
    """Ejecución guardada con su validez calculada al leerla."""

    preset: RunPreset
    problem: Msg | None

    @property
    def valid(self) -> bool:
        return self.problem is None


def _require_editor(membership: Membership) -> None:
    if not membership.can("editor"):
        raise ProjectForbiddenError()


def _spec(operation: str) -> OperationSpec:
    spec = get_operation(operation)
    if not spec.form:
        raise PresetOperationError(Msg("presets.operation_not_allowed", operation=operation))
    return spec


def _clean(db: Session, membership: Membership, operation: str, params: dict[str, Any]) -> dict[str, Any]:
    """Parámetros validados de ``operation`` con sus alias de conexión comprobados en el proyecto.

    Raises:
        UnknownOperationError, PresetOperationError, RunParamsError: Operación o parámetros no válidos (422).
    """
    spec = _spec(operation)
    clean = validate_params(spec, params)
    for alias in spec.connection_params(clean):
        try:
            get_project_connection(db, membership.project, alias)
        except AppError:
            raise RunParamsError(Msg("runs.unknown_alias", alias=alias)) from None
    return clean


def problem(db: Session, membership: Membership, preset: RunPreset) -> Msg | None:
    """Motivo por el que ``preset`` ya no se puede lanzar, o ``None`` si es válida."""
    try:
        _clean(db, membership, preset.operation, dict(preset.params))
    except AppError as exc:
        return exc.detail or exc.title
    return None


def list_presets(db: Session, membership: Membership) -> list[PresetView]:
    """Ejecuciones guardadas del proyecto, por nombre, con su validez."""
    rows = db.scalars(
        select(RunPreset).where(RunPreset.project_id == membership.project.id).order_by(RunPreset.name)
    ).all()
    return [PresetView(row, problem(db, membership, row)) for row in rows]


def get_preset(db: Session, membership: Membership, preset_id: int) -> RunPreset:
    """La ejecución guardada ``preset_id`` del proyecto.

    Raises:
        PresetNotFoundError: No existe o es de otro proyecto (404, sin revelar cuál).
    """
    preset = db.get(RunPreset, preset_id)
    if preset is None or preset.project_id != membership.project.id:
        raise PresetNotFoundError()
    return preset


def _commit_unique(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise PresetConflictError(Msg("presets.name_taken")) from None


def _source_run(db: Session, membership: Membership, run_id: str) -> Run:
    run = db.get(Run, run_id)
    if run is None or run.project_id != membership.project.id:
        raise RunNotFoundError()
    return run


def create_preset(
    db: Session,
    user: User,
    membership: Membership,
    *,
    name: str,
    operation: str | None = None,
    params: dict[str, Any] | None = None,
    from_run: str | None = None,
    ctx: RequestContext,
) -> PresetView:
    """Guarda una ejecución: con ``operation`` y ``params`` o copiando los de la ejecución ``from_run`` del proyecto.

    Raises:
        ProjectForbiddenError: Rol inferior a ``editor`` (403).
        RunNotFoundError: ``from_run`` no existe o es de otro proyecto (404).
        PresetConflictError: Nombre repetido en el proyecto (409).
        UnknownOperationError, PresetOperationError, RunParamsError: Operación o parámetros no válidos (422).
    """
    _require_editor(membership)
    if from_run is not None:
        run = _source_run(db, membership, from_run)
        operation, params = run.operation, dict(run.params)
    if operation is None:
        raise PresetOperationError(Msg("presets.operation_required"))
    clean = _clean(db, membership, operation, params or {})
    preset = RunPreset(
        project_id=membership.project.id, name=name, operation=operation, params=clean, created_by=user.id
    )
    db.add(preset)
    _commit_unique(db)
    audit.record(
        db, action=AuditAction.PROJECT_PRESET_CREATE, ctx=ctx, actor_id=user.id, target_type="run_preset",
        target_id=str(preset.id),
        details={"project_id": membership.project.id, "name": name, "operation": operation, "from_run": from_run},
    )  # fmt: skip
    db.commit()
    return PresetView(preset, None)


def update_preset(
    db: Session,
    user: User,
    membership: Membership,
    preset: RunPreset,
    *,
    changes: dict[str, Any],
    ctx: RequestContext,
) -> PresetView:
    """Cambia ``name`` y/o ``params`` (los parámetros se validan de nuevo).

    Raises:
        ProjectForbiddenError, PresetConflictError, PresetOperationError, RunParamsError: Como al crear.
    """
    _require_editor(membership)
    if "params" in changes:
        preset.params = _clean(db, membership, preset.operation, changes["params"] or {})
    if "name" in changes:
        preset.name = changes["name"]
    _commit_unique(db)
    audit.record(
        db, action=AuditAction.PROJECT_PRESET_UPDATE, ctx=ctx, actor_id=user.id, target_type="run_preset",
        target_id=str(preset.id),
        details={"project_id": membership.project.id, "fields": sorted(changes)},
    )  # fmt: skip
    db.commit()
    return PresetView(preset, problem(db, membership, preset))


def delete_preset(db: Session, user: User, membership: Membership, preset: RunPreset, *, ctx: RequestContext) -> None:
    """Borra la ejecución guardada (las ejecuciones que lanzó se quedan).

    Raises:
        ProjectForbiddenError: Rol inferior a ``editor`` (403).
    """
    _require_editor(membership)
    audit.record(
        db, action=AuditAction.PROJECT_PRESET_DELETE, ctx=ctx, actor_id=user.id, target_type="run_preset",
        target_id=str(preset.id), details={"project_id": membership.project.id, "name": preset.name},
    )  # fmt: skip
    db.delete(preset)
    db.commit()


def launch(
    db: Session,
    user: User,
    membership: Membership,
    preset: RunPreset,
    *,
    settings: Settings,
    ctx: RequestContext,
    schedule_id: int | None = None,
) -> Run:
    """Encola una ejecución con la operación y los parámetros guardados (``schedule_id``: la lanza su programación, M3).

    Raises:
        PresetOperationError, RunParamsError: La ejecución guardada ya no es válida (422).
        Los de :func:`app.domain.runs.service.enqueue` (403, 409 cuota o destino, 429 cola).
    """
    _require_editor(membership)
    _spec(preset.operation)
    return service.enqueue(
        db, user, membership, operation=preset.operation, params=dict(preset.params), settings=settings, ctx=ctx,
        preset_id=preset.id, schedule_id=schedule_id, schedule_name=preset.name if schedule_id is not None else None,
    )  # fmt: skip
