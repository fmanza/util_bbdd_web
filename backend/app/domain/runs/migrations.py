"""Migración DDL (Fase 7, ADR-008): plan guardado y reglas para encolar ``migrate_plan``, ``migrate_apply`` y
``migrate_undo``.

Escribir en una BD destino exige, **al encolar**:

1. Permiso ``ddl.apply`` del rol (ADR-014) y rol ``owner`` en el proyecto.
2. Un plan ``migrate_plan`` correcto del mismo proyecto, sin avisos ``ERROR`` ni FK entre tipos distintos
   con destino MariaDB/MySQL (``fk_blocking``).
3. Conexión destino del proyecto **no** ``read_only`` y del motor del plan.
4. Para ``apply``: un modo seco (``dry_run``) correcto del mismo plan, conexión y **base real** de hace menos de
   ``DRY_RUN_MAX_AGE``, y ``confirm`` igual al alias del destino (``alias/base`` si se eligió otra base).
5. Ninguna otra escritura activa sobre esa base, en ningún proyecto (``targets.active_write``).

Borrar lo creado (``migrate_undo``) exige lo mismo, con su propia comprobación previa, y que la aplicación haya fallado
o se haya cancelado, que la conexión siga yendo a la misma base y que ninguna migración posterior haya vuelto a crear
esas tablas allí (``_check_not_superseded``).

El job reconstruye el plan revisado (``migration_plan.json``, util_bbdd 4.3.0) y compara el hash de las sentencias
antes de tocar el destino. Los planes anteriores a la 1.3.0 no lo tienen: se rechazan y hay que volver a planificar.
"""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import TERMINAL_STATUSES, ProjectConnection, Run, User, utcnow
from app.domain.projects.service import Membership, get_project_connection
from app.domain.runs.errors import ArtifactNotFoundError, RunStateError
from app.domain.runs.service import get_artifact_by_path
from app.domain.runs.targets import (
    check_confirm,
    check_no_write,
    check_target,
    check_writer,
    fingerprint,
    params_error,
    run_fingerprint,
    write_target,
)
from app.i18n import Msg
from app.integrations.util_bbdd.catalog import migration_engines
from app.integrations.util_bbdd.databases import DATABASE_ENGINES
from app.integrations.util_bbdd.migrate_target import applied_positions

PLAN_PATH: Final = "outputs/plan/plan.json"
#: ``MigrationPlan.to_dict()`` (util_bbdd 4.3.0, GAPS G26); no existe en los planes anteriores a la 1.3.0.
UTIL_BBDD_PLAN_PATH: Final = "outputs/plan/migration_plan.json"
REPORT_PATH: Final = "outputs/plan/report.json"
#: Rastro por sentencia de una aplicación: dice qué se aplicó si el job murió antes de escribir el informe.
AUDIT_PATH: Final = "outputs/audit/migracion.jsonl"
PLAN_MAX_BYTES: Final = 20 * 1024 * 1024
DRY_RUN_MAX_AGE: Final = timedelta(minutes=60)


class MigrationForbiddenError(AppError):
    status = 403


class PlanNotAvailableError(AppError):
    status = 404


class PlanTooLargeError(AppError):
    status = 413


def load_plan(db: Session, run: Run, settings: Settings) -> dict[str, Any]:
    """Plan guardado de una ``migrate_plan`` correcta.

    Raises:
        PlanNotAvailableError: No es un plan correcto, o está purgado.
        PlanTooLargeError: El JSON supera ``PLAN_MAX_BYTES``.
    """
    if run.operation != "migrate_plan" or run.status != "succeeded":
        raise PlanNotAvailableError()
    try:
        artifact, path = get_artifact_by_path(db, run, PLAN_PATH, settings)
    except ArtifactNotFoundError:
        raise PlanNotAvailableError() from None
    if artifact.size_bytes > PLAN_MAX_BYTES:
        raise PlanTooLargeError()
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def load_stored_plan(db: Session, run: Run, settings: Settings) -> Any | None:
    """``MigrationPlan.to_dict()`` guardado por la ``migrate_plan``; ``None`` si el plan es anterior a la 1.3.0
    (ya no se pueden aplicar).

    Raises:
        PlanTooLargeError: El JSON supera ``PLAN_MAX_BYTES``.
    """
    try:
        artifact, path = get_artifact_by_path(db, run, UTIL_BBDD_PLAN_PATH, settings)
    except ArtifactNotFoundError:
        return None
    if artifact.size_bytes > PLAN_MAX_BYTES:
        raise PlanTooLargeError()
    return json.loads(path.read_text(encoding="utf-8"))


def load_report(db: Session, run: Run, settings: Settings) -> dict[str, Any] | None:
    """``report.json`` de una ``migrate_apply`` o ``migrate_undo``; ``None`` si no lo tiene (o se purgó)."""
    try:
        _, path = get_artifact_by_path(db, run, REPORT_PATH, settings)
    except ArtifactNotFoundError:
        return None
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def load_applied_positions(db: Session, run: Run, settings: Settings) -> list[int]:
    """Sentencias que aplicó ``run`` (``migrate_apply``): de su informe o, si no lo tiene, de su auditoría."""
    report = load_report(db, run, settings)
    if report is not None:
        return applied_positions(report, None)
    try:
        _, path = get_artifact_by_path(db, run, AUDIT_PATH, settings)
    except ArtifactNotFoundError:
        return []
    return applied_positions(None, path)


def confirm_text(link: ProjectConnection, settings: Settings, database: str | None) -> str:
    """Lo que se escribe para confirmar: el alias, o ``alias/base`` si no es la base de la conexión."""
    if database is None or fingerprint(link, settings, database) == fingerprint(link, settings):
        return link.alias
    return f"{link.alias}/{database}"


def run_confirm_text(db: Session, run: Run, settings: Settings) -> str | None:
    """Lo que habrá que escribir para aplicar o borrar en el destino de ``run`` (``None`` si ya no está)."""
    target = write_target(db, run)
    if target is None:
        return None
    try:
        link = get_project_connection(db, run.project, target.alias)
    except AppError:
        return None
    return confirm_text(link, settings, target.database)


def can_apply(user: User, membership: Membership) -> bool:
    """Permiso para lanzar ``migrate_apply`` (modo seco o aplicar)."""
    return user.can("ddl.apply") and membership.role == "owner"


def check_plan(db: Session, membership: Membership, params: dict[str, Any]) -> None:
    """``migrate_plan``: el origen es un motor de migración y distinto del destino."""
    link = get_project_connection(db, membership.project, params["source_connection"])
    db_type = link.connection.db_type
    if db_type not in migration_engines()[0]:
        raise params_error("source_connection", Msg("runs.migrate.source_unsupported", engine=db_type))
    if db_type == params["target_engine"]:
        raise params_error("target_engine", Msg("runs.migrate.same_engine"))


def check_apply(db: Session, user: User, membership: Membership, params: dict[str, Any], settings: Settings) -> None:
    """Reglas de ADR-008 para ``migrate_apply`` (ver la cabecera del módulo).

    Raises:
        MigrationForbiddenError: Sin permiso o sin rol owner (403).
        RunParamsError: Plan, destino, modo seco o confirmación no válidos (422).
        RunStateError: Plan con errores u otra aplicación en curso sobre el destino (409).
    """
    check_writer(
        user,
        membership,
        permission="ddl.apply",
        error=MigrationForbiddenError,
        owner_only=Msg("runs.migrate.owner_only"),
    )
    plan_run = db.get(Run, params["plan_run"])
    if plan_run is None or plan_run.project_id != membership.project.id:
        raise params_error("plan_run", Msg("runs.migrate.plan_missing"))
    try:
        plan = load_plan(db, plan_run, settings)
    except AppError:
        raise params_error("plan_run", Msg("runs.migrate.plan_invalid")) from None
    if plan.get("error_count"):
        raise RunStateError(Msg("runs.migrate.plan_errors"))
    if plan.get("fk_blocking"):
        raise RunStateError(Msg("runs.migrate.fk_blocking"))
    if load_stored_plan(db, plan_run, settings) is None:
        raise params_error("plan_run", Msg("runs.migrate.plan_too_old"))
    alias = params["target_connection"]
    link = get_project_connection(db, membership.project, alias)
    check_target(
        link,
        plan.get("target_engine"),
        field="target_connection",
        engine_msg=Msg("runs.migrate.plan_other_engine", engine=str(plan.get("target_engine"))),
    )
    database = params.get("target_database")
    if database is not None and link.connection.db_type not in DATABASE_ENGINES:
        raise params_error("target_database", Msg("runs.migrate.database_not_selectable"))
    if params["mode"] == "apply":
        dry = _check_dry_run(db, membership, params)
        if (load_report(db, dry, settings) or {}).get("target_fingerprint") != fingerprint(link, settings, database):
            raise params_error("dry_run_run", Msg("runs.migrate.dry_run_other_database"))
        _check_confirm(params, confirm_text(link, settings, database))
    check_no_write(db, link, settings, Msg("runs.migrate.write_in_progress"), database=database)


def _check_confirm(params: dict[str, Any], expected: str) -> None:
    check_confirm(params, expected, Msg("runs.migrate.confirm_target", text=expected))


def _check_dry_run(db: Session, membership: Membership, params: dict[str, Any]) -> Run:
    dry_id = params.get("dry_run_run")
    dry = db.get(Run, dry_id) if dry_id else None
    valid = (
        dry is not None
        and dry.project_id == membership.project.id
        and dry.operation == "migrate_apply"
        and dry.status == "succeeded"
        and dry.params.get("mode") == "dry_run"
        and dry.params.get("plan_run") == params["plan_run"]
        and dry.params.get("target_connection") == params["target_connection"]
    )
    if not valid or dry is None:
        raise params_error("dry_run_run", Msg("runs.migrate.dry_run_required"))
    if _too_old(dry):
        raise params_error("dry_run_run", Msg("runs.migrate.dry_run_expired"))
    return dry


def _too_old(run: Run) -> bool:
    return run.finished_at is None or utcnow() - run.finished_at > DRY_RUN_MAX_AGE


# --- borrar lo creado --------------------------------------------------------------------------------------------


def check_undo(db: Session, user: User, membership: Membership, params: dict[str, Any], settings: Settings) -> None:
    """Reglas para ``migrate_undo`` (ver la cabecera del módulo).

    Raises:
        MigrationForbiddenError: Sin permiso o sin rol owner (403).
        RunParamsError: Aplicación, destino, comprobación previa o confirmación no válidos (422).
        RunStateError: Nada que borrar, tablas creadas de nuevo después u otra escritura en curso (409).
    """
    check_writer(
        user,
        membership,
        permission="ddl.apply",
        error=MigrationForbiddenError,
        owner_only=Msg("runs.migrate.owner_only"),
    )
    applied = db.get(Run, params["apply_run"])
    if (
        applied is None
        or applied.project_id != membership.project.id
        or applied.operation != "migrate_apply"
        or applied.params.get("mode") != "apply"
        or applied.status not in {"failed", "cancelled"}
    ):
        raise params_error("apply_run", Msg("runs.migrate.undo_run_invalid"))
    plan = undo_plan(db, applied, settings)
    alias = applied.params["target_connection"]
    link = get_project_connection(db, membership.project, alias)
    check_target(
        link,
        plan.get("target_engine"),
        field="apply_run",
        engine_msg=Msg("runs.migrate.plan_other_engine", engine=str(plan.get("target_engine"))),
    )
    database = applied.params.get("target_database")
    if not same_target(applied, load_report(db, applied, settings), link, settings):
        raise params_error("apply_run", Msg("runs.migrate.undo_other_target", alias=alias))
    if not load_applied_positions(db, applied, settings):
        raise RunStateError(Msg("runs.migrate.undo_nothing"))
    _check_not_superseded(db, applied, plan, fingerprint(link, settings, database), settings)
    if params["mode"] == "apply":
        dry = _check_undo_dry_run(db, membership, params)
        # sin huella en la aplicación, ``same_target`` no la compara: se borra solo donde se enseñó la lista
        if (load_report(db, dry, settings) or {}).get("target_fingerprint") != fingerprint(link, settings, database):
            raise params_error("dry_run_run", Msg("runs.migrate.undo_dry_run_required"))
        _check_confirm(params, confirm_text(link, settings, database))
    check_no_write(db, link, settings, Msg("runs.migrate.write_in_progress"), database=database)


def undo_plan(db: Session, applied: Run, settings: Settings) -> dict[str, Any]:
    """Plan (``plan.json``) de una aplicación; hace falta también el de util_bbdd para saber qué creó (422 si no)."""
    plan_run = db.get(Run, applied.params.get("plan_run"))
    try:
        if plan_run is None or load_stored_plan(db, plan_run, settings) is None:
            raise PlanNotAvailableError()
        return load_plan(db, plan_run, settings)
    except AppError:
        raise params_error("apply_run", Msg("runs.migrate.undo_plan_gone")) from None


def same_target(applied: Run, report: dict[str, Any] | None, link: ProjectConnection, settings: Settings) -> bool:
    """Si la conexión sigue yendo a la base donde se aplicó.

    Las aplicaciones anteriores a la 3.15.0 y las que murieron sin informe no guardaron la huella: basta con que la
    conexión ya estuviera en el proyecto con ese alias. util_bbdd solo borra tablas vacías con las columnas del plan.
    """
    stored = (report or {}).get("target_fingerprint")
    if stored is None:
        return link.created_at <= applied.created_at
    return bool(stored == fingerprint(link, settings, applied.params.get("target_database")))


def _object_names(plan: dict[str, Any]) -> set[str]:
    return {str(item["name"]).casefold() for kind in ("tables", "views") for item in plan.get(kind) or []}


def _check_not_superseded(db: Session, applied: Run, plan: dict[str, Any], target: str, settings: Settings) -> None:
    """Ninguna aplicación posterior en esa base creó objetos con los mismos nombres: ya no serían los de ``applied``.

    Ante la duda (informe o plan purgados) se da por creado: el error es no borrar, no borrar de más.
    """
    later = db.scalars(
        select(Run).where(
            Run.operation == "migrate_apply",
            Run.created_at > applied.created_at,
            Run.started_at.is_not(None),
            Run.status.in_((*TERMINAL_STATUSES, "purged")),
        )
    ).all()
    names = _object_names(plan)
    for run in later:
        if run.params.get("mode") != "apply" or run_fingerprint(db, run, settings) != target:
            continue
        if load_report(db, run, settings) is not None and not load_applied_positions(db, run, settings):
            continue
        plan_run = db.get(Run, run.params.get("plan_run"))
        try:
            other = load_plan(db, plan_run, settings) if plan_run is not None else None
        except AppError:
            other = None
        if other is None or names & _object_names(other):
            raise RunStateError(Msg("runs.migrate.undo_superseded"))


def _check_undo_dry_run(db: Session, membership: Membership, params: dict[str, Any]) -> Run:
    dry = db.get(Run, params["dry_run_run"]) if params.get("dry_run_run") else None
    if (
        dry is None
        or dry.project_id != membership.project.id
        or dry.operation != "migrate_undo"
        or dry.status != "succeeded"
        or dry.params.get("mode") != "dry_run"
        or dry.params.get("apply_run") != params["apply_run"]
    ):
        raise params_error("dry_run_run", Msg("runs.migrate.undo_dry_run_required"))
    if _too_old(dry):
        raise params_error("dry_run_run", Msg("runs.migrate.undo_dry_run_expired"))
    return dry
