"""``migrate_plan``, ``migrate_apply`` y ``migrate_undo``: migración DDL de util_bbdd como ejecuciones (ADR-008)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from typing import Any, Final

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import Run, User
from app.db.session import new_session
from app.domain.projects.service import get_membership, get_project_connection
from app.domain.runs.migrations import (
    REPORT_PATH,
    load_applied_positions,
    load_plan,
    load_report,
    load_stored_plan,
    same_target,
)
from app.domain.runs.operations import (
    MigrateApplyParams,
    MigratePlanParams,
    MigrateUndoParams,
    parse_column_overrides,
    parse_type_overrides,
)
from app.domain.runs.targets import fingerprint
from app.i18n import Msg
from app.integrations.util_bbdd.excel_reports import ReportLocale, write_target_report
from app.integrations.util_bbdd.isolated import classify
from app.integrations.util_bbdd.migrate import (
    PlanChangedError,
    PlannerOptions,
    PlanOutdatedError,
    create_plan,
    restore_plan,
)
from app.integrations.util_bbdd.migrate_target import (
    ApplyReport,
    DryRunTarget,
    FkTypeMismatchError,
    PlanBlockedError,
    TargetChangedError,
    TargetConflictError,
    UndoReport,
    apply_plan,
    undo_plan,
)
from app.integrations.util_bbdd.progress import RunProgress
from app.jobs.context import JobContext, JobError
from app.jobs.operations.documentation import library_msg
from app.workspace.layout import write_json_atomic

#: Códigos de util_bbdd 6.0.0 (G58) de un par de motores que ``MigrationPlanner`` no admite.
_UNSUPPORTED_CODES = frozenset(
    {
        "MIGRATE_ENGINE_PAIR_UNSUPPORTED",
        "MIGRATE_SAME_ENGINE",
        "MIGRATE_SOURCE_ENGINE_UNSUPPORTED",
        "MIGRATE_TARGET_ENGINE_UNSUPPORTED",
    }
)


#: Códigos de util_bbdd 9.1.0 de ``column_overrides`` → clave del mensaje (la versión, como ``type_overrides``).
_COLUMN_OVERRIDE_CODES = {
    "MIGRATE_COLUMN_OVERRIDE_UNKNOWN_COLUMN": "jobs.migrate.column_override_unknown",
    "MIGRATE_COLUMN_OVERRIDE_FK_COLUMN": "jobs.migrate.column_override_fk",
    "MIGRATE_COLUMN_OVERRIDE_NO_CHOICES": "jobs.migrate.column_override_no_choices",
    "MIGRATE_COLUMN_OVERRIDE_INVALID": "jobs.migrate.column_override_invalid",
    "MIGRATE_COLUMN_OVERRIDE_KEY_INVALID": "jobs.migrate.column_override_unknown",
    "MIGRATE_COLUMN_OVERRIDE_NOT_TEXT": "jobs.migrate.column_override_unknown",
}


def _options(params: MigratePlanParams) -> PlannerOptions:
    return PlannerOptions(
        **params.model_dump(include=set(PlannerOptions.__dataclass_fields__) - {"type_overrides", "column_overrides"}),
        type_overrides=tuple(parse_type_overrides(params.type_overrides).items()),
        column_overrides=tuple(parse_column_overrides(params.column_overrides).items()),
    )


def _job_error(exc: Exception) -> JobError:
    if isinstance(exc, JobError):
        return exc
    code = getattr(exc, "code", None)  # util_bbdd 6.0.0: código estable de la validación (G58)
    if code in _COLUMN_OVERRIDE_CODES:  # util_bbdd 9.1.0: tipo por columna (se valida al planificar)
        params = getattr(exc, "params", {})
        return JobError(
            "invalid_params",
            Msg(
                _COLUMN_OVERRIDE_CODES[code],
                key=str(params.get("key", "")),
                source_type=str(params.get("source_type", "")),
                target_type=str(params.get("target_type", "")),
            ),
        )
    if code in {"MIGRATE_TYPE_OVERRIDE_UNAVAILABLE", "MIGRATE_COLUMN_OVERRIDE_UNAVAILABLE"}:  # util_bbdd 9.1.0
        params = getattr(exc, "params", {})
        return JobError(
            "invalid_params",
            Msg(
                "jobs.migrate.type_override_unavailable",
                source_type=str(params.get("source_type", "")),
                target_type=str(params.get("target_type", "")),
                version=str(params.get("min_version") or "—"),
            ),
        )
    if code == "MIGRATE_TYPE_OVERRIDE_NEEDS_EXTENDED":
        return JobError("invalid_params", Msg("jobs.migrate.type_override_needs_extended"))
    if code in {"MIGRATE_TYPE_OVERRIDE_INVALID", "MIGRATE_TYPE_OVERRIDE_NO_CHOICES"}:
        params = getattr(exc, "params", {})
        return JobError(
            "invalid_params",
            Msg(
                "jobs.migrate.type_override_invalid",
                source_type=str(params.get("source_type", "")),
                target_type=str(params.get("target_type", "")),
            ),
        )
    if code in _UNSUPPORTED_CODES:
        return JobError("invalid_params", Msg("jobs.migrate.engines_unsupported"))
    if code == "TABLE_FILTER_NO_MATCH":  # ``plan(table_filter=...)`` sin ninguna tabla ni vista que case
        return JobError("invalid_params", Msg("jobs.migrate.no_matching_tables"))
    code = classify(exc)
    return JobError(code, library_msg(code, exc))


def run_plan(ctx: JobContext) -> None:
    params = MigratePlanParams.model_validate(ctx.params)
    ctx.progress("connecting", f"Leyendo el origen «{params.source_connection}»")
    db_type, conn_params = ctx.connection_params(params.source_connection)
    ctx.progress("running", f"Planificando la migración {db_type} → {params.target_engine}")
    try:
        summary = create_plan(
            db_type,
            conn_params,
            schema=params.source_schema,
            target_engine=params.target_engine,
            options=_options(params),
            outputs_dir=ctx.run_dir / "outputs",
            locale=params.locale,
        )
    except Exception as exc:  # frontera de util_bbdd: el log solo lleva el tipo
        ctx.logger.error("Plan fallido", extra={"exc_type": type(exc).__name__})
        raise _job_error(exc) from None
    ctx.logger.info("Plan generado", extra=summary)
    blocked = f"; {summary['errors']} errores impiden aplicarlo" if summary["errors"] else ""
    ctx.progress(
        "reporting", f"{summary['tables']} tablas, {summary['statements']} sentencias, {summary['warnings']} avisos"
        f"{blocked}", 100,
    )  # fmt: skip


@dataclass(frozen=True)
class _Target:
    """Lo que se vuelve a leer en el worker: el plan y la base real a la que va la conexión."""

    plan: dict[str, Any]
    stored: Any
    alias: str
    database: str | None
    fingerprint: str
    #: Informe del que depende la ejecución: el modo seco (al aplicar) o la aplicación (al borrar).
    previous: dict[str, Any]
    #: Idioma del Excel: el que se eligió al planificar (los planes anteriores a la 3.17.0, en español).
    locale: ReportLocale = "es"


def _recheck(ctx: JobContext, params: MigrateApplyParams) -> _Target:
    """Vuelve a comprobar en el worker permiso, rol owner, plan y destino (pudieron cambiar desde que se encoló)."""
    with new_session() as db:
        run = _recheck_writer(ctx, db)
        dry = db.get(Run, params.dry_run_run) if params.mode == "apply" and params.dry_run_run else None
        previous = load_report(db, dry, ctx.settings) if dry is not None else None
        if params.mode == "apply" and previous is None:
            raise JobError("invalid_params", Msg("jobs.migrate.dry_run_gone"))
        target = _recheck_target(
            ctx, db, run, params.plan_run, params.target_connection, params.target_database, previous or {}
        )
        if params.mode == "apply" and target.previous.get("target_fingerprint") != target.fingerprint:
            raise JobError("target_changed", Msg("jobs.migrate.target_changed"))
        return target


def _recheck_undo(ctx: JobContext, params: MigrateUndoParams) -> tuple[_Target, list[int]]:
    """Como :func:`_recheck`, para borrar lo que creó ``params.apply_run``, con las posiciones que aplicó."""
    with new_session() as db:
        run = _recheck_writer(ctx, db)
        applied = db.get(Run, params.apply_run)
        if applied is None or applied.project_id != ctx.project_id:
            raise JobError("invalid_params", Msg("jobs.migrate.apply_gone"))
        previous = load_report(db, applied, ctx.settings)
        alias = str(applied.params.get("target_connection"))
        target = _recheck_target(
            ctx, db, run, str(applied.params.get("plan_run")), alias, applied.params.get("target_database"),
            previous or {},
        )  # fmt: skip
        if not same_target(applied, previous, get_project_connection(db, run.project, alias), ctx.settings):
            raise JobError("target_changed", Msg("jobs.migrate.target_changed"))
        if params.mode == "apply":  # se borra solo donde se enseñó la lista
            dry = db.get(Run, params.dry_run_run) if params.dry_run_run else None
            shown = load_report(db, dry, ctx.settings) if dry is not None else None
            if (shown or {}).get("target_fingerprint") != target.fingerprint:
                raise JobError("target_changed", Msg("jobs.migrate.target_changed"))
        return target, load_applied_positions(db, applied, ctx.settings)


def _recheck_writer(ctx: JobContext, db: Session) -> Run:
    run = db.get(Run, ctx.run_id)
    user = db.get(User, run.user_id) if run and run.user_id else None
    if run is None or user is None or not user.is_active or not user.can("ddl.apply"):
        raise JobError("forbidden", Msg("jobs.no_permission_for", action=Msg("jobs.action.migrate")))
    try:
        membership = get_membership(db, user, ctx.project_id)
    except AppError:
        raise JobError("forbidden", Msg("jobs.not_member")) from None
    if membership.role != "owner":
        raise JobError("forbidden", Msg("jobs.owner_only_for", action=Msg("jobs.action.migrate")))
    return run


def _recheck_target(
    ctx: JobContext, db: Session, run: Run, plan_id: str, alias: str, database: str | None, previous: dict[str, Any]
) -> _Target:
    plan_run = db.get(Run, plan_id)
    if plan_run is None or plan_run.project_id != ctx.project_id:
        raise JobError("invalid_params", Msg("jobs.migrate.plan_gone"))
    try:
        plan = load_plan(db, plan_run, ctx.settings)
        stored = load_stored_plan(db, plan_run, ctx.settings)
    except AppError:
        raise JobError("invalid_params", Msg("jobs.migrate.plan_unavailable")) from None
    if stored is None:  # plan anterior a la 1.3.0
        raise JobError("invalid_params", Msg("jobs.migrate.plan_too_old"))
    try:
        link = get_project_connection(db, run.project, alias)
    except AppError:
        raise JobError("invalid_params", Msg("jobs.connection_alias_gone", alias=alias)) from None
    if link.connection.read_only:
        raise JobError("forbidden", Msg("jobs.target_read_only"))
    if link.connection.db_type != plan.get("target_engine"):
        raise JobError("invalid_params", Msg("jobs.target_engine_changed", engine=plan.get("target_engine")))
    locale: ReportLocale = "en" if plan_run.params.get("locale") == "en" else "es"
    return _Target(plan, stored, alias, database, fingerprint(link, ctx.settings, database), previous, locale)


def _write_report(ctx: JobContext, report: ApplyReport | UndoReport, target: _Target) -> None:
    """``report.json`` y después su Excel: si el proceso muere al escribirlo, lo aplicado ya consta."""
    path = ctx.run_dir / REPORT_PATH
    write_json_atomic(path, {**report.to_dict(), "target_fingerprint": target.fingerprint})
    report.excel = write_target_report(report.raw, ctx.run_dir / "outputs", target.locale)
    if report.excel is not None:
        with suppress(OSError):  # disco lleno: queda el informe anterior, que solo no dice nada del Excel
            write_json_atomic(path, {**report.to_dict(), "target_fingerprint": target.fingerprint})


#: Texto de cada fase de util_bbdd en el progreso del run.
_PHASES: Final = {"statements": "Sentencias", "undo": "Borrando lo creado"}


def _progress(ctx: JobContext, phases: Sequence[str]) -> RunProgress:
    return RunProgress(
        lambda message, pct: ctx.progress("running", message, pct), ctx.cancel_requested, phases, _PHASES
    )


def _guarded[T](ctx: JobContext, mode: str, call: Callable[[], T]) -> T:
    """Ejecuta ``call`` y convierte en ``JobError`` los errores del plan, del destino y de util_bbdd."""
    try:
        return call()
    except PlanOutdatedError:
        raise JobError("plan_changed", Msg("jobs.migrate.plan_outdated")) from None
    except PlanChangedError:
        raise JobError("plan_changed", Msg("jobs.migrate.plan_not_reviewed")) from None
    except PlanBlockedError:
        raise JobError("plan_blocked", Msg("jobs.migrate.plan_blocked")) from None
    except FkTypeMismatchError:
        raise JobError("fk_type_mismatch", Msg("jobs.migrate.fk_type_mismatch")) from None
    except TargetChangedError as exc:
        key = "jobs.migrate.target_changed" if exc.what == "database" else "jobs.migrate.target_text_changed"
        raise JobError("target_changed", Msg(key)) from None
    except JobError, TargetConflictError:
        raise
    except Exception as exc:  # frontera de util_bbdd
        ctx.logger.error("Migración fallida", extra={"exc_type": type(exc).__name__, "mode": mode})
        raise _job_error(exc) from None


def run_apply(ctx: JobContext) -> None:
    params = MigrateApplyParams.model_validate(ctx.params)
    ctx.progress("preparing", "Comprobando permiso, plan y destino")
    target = _recheck(ctx, params)
    connection = ctx.connection_params(target.alias, target.database)
    dry_run = params.mode == "dry_run"
    verb = "Validando (modo seco)" if dry_run else "Aplicando"
    ctx.progress("running", f"{verb} {len(target.plan['statements'])} sentencias en «{_place(target)}»")
    phases = ["statements", "undo"] if params.on_error == "undo" else ["statements"]
    try:
        report = _guarded(
            ctx,
            params.mode,
            lambda: apply_plan(
                restore_plan(target.stored, target.plan["statements_hash"]),
                connection,
                mode=params.mode,
                outputs_dir=ctx.run_dir / "outputs",
                progress=None if dry_run else _progress(ctx, phases),
                on_error=params.on_error,
                skip_missing_references=params.skip_missing_references,
                expected=DryRunTarget.from_report(target.previous),
            ),
        )
    except TargetConflictError as exc:
        conflict = ApplyReport(params.mode, target.plan["statements_hash"], 0, conflicts=exc.tables)
        conflict.raw = exc.raw
        _write_report(ctx, conflict, target)
        raise JobError("target_conflict", Msg("jobs.migrate.target_conflict", tables=", ".join(exc.tables))) from None
    _write_report(ctx, report, target)
    ctx.logger.info(
        "Migración",
        extra={
            "mode": params.mode, "applied": report.applied, "failed": len(report.failures),
            "skipped": len(report.skipped), "conflicts": report.conflicts,
        },
    )  # fmt: skip
    if dry_run and ctx.cancel_requested():  # el modo seco no escribe: para al terminar
        raise JobError("cancelled", Msg("jobs.cancelled_by_user"))
    _raise_for_report(report)
    skipped = f"; {len(report.skipped)} claves sin crear (pendientes.sql)" if report.skipped else ""
    message = (
        f"Modo seco correcto: {report.statements} sentencias listas para aplicar"
        if dry_run
        else f"{report.applied} sentencias aplicadas{skipped}"
    )
    ctx.progress("reporting", message, 100)


def _place(target: _Target) -> str:
    return target.alias if target.database is None else f"{target.alias}/{target.database}"


def run_undo(ctx: JobContext) -> None:
    params = MigrateUndoParams.model_validate(ctx.params)
    dry_run = params.mode == "dry_run"
    ctx.progress("preparing", "Comprobando permiso, aplicación y destino")
    target, positions = _recheck_undo(ctx, params)
    connection = ctx.connection_params(target.alias, target.database)
    verb = "Mirando qué se borraría" if dry_run else "Borrando lo creado"
    ctx.progress("running", f"{verb} en «{_place(target)}»")
    report = _guarded(
        ctx,
        params.mode,
        lambda: undo_plan(
            restore_plan(target.stored, target.plan["statements_hash"]),
            connection,
            positions,
            dry_run=dry_run,
            outputs_dir=ctx.run_dir / "outputs",
            progress=_progress(ctx, ["undo"]),
            expected=DryRunTarget(target.previous.get("database"), target.previous.get("schema")),
        ),
    )
    _write_report(ctx, report, target)
    ctx.logger.info(
        "Borrado de lo creado", extra={"mode": params.mode, "undone": len(report.undone), "kept": len(report.kept)}
    )
    if report.cancelled:
        raise JobError("cancelled", Msg("jobs.migrate.undo_cancelled", undone=len(report.undone)))
    if report.error is not None:
        raise JobError("undo_failed", Msg("jobs.migrate.undo_failed", error=report.error))
    done = "Se borrarían" if dry_run else "Borrados"
    kept = f"; se quedan {len(report.kept)}" if report.kept else ""
    ctx.progress("reporting", f"{done} {len(report.undone)} objetos{kept}", 100)


def _raise_for_report(report: ApplyReport) -> None:
    """Convierte en fallo lo que impide aplicar (modo seco) o lo que falló a medias (aplicar)."""
    if report.mode == "dry_run":
        _raise_for_dry_run(report)
        return
    counts = {"applied": report.applied, "statements": report.statements}
    if report.cancelled and report.undo is None:
        raise JobError("cancelled", Msg("jobs.migrate.cancelled", **counts))
    if report.error is None:
        return
    details = {**counts, "failed": len(report.failures), "error": report.error}
    if report.undo is not None:
        undone, kept = len(report.undo["undone"]), len(report.undo["kept"])
        if report.cancelled:
            raise JobError("cancelled", Msg("jobs.migrate.apply_undo_cancelled", **details, undone=undone))
        if report.undo["error"] is not None:
            raise JobError(
                "apply_partial", Msg("jobs.migrate.apply_undo_failed", **details, undo_error=report.undo["error"])
            )
        key = "jobs.migrate.apply_undone" if report.undo["complete"] else "jobs.migrate.apply_undone_partly"
        raise JobError("apply_undone", Msg(key, **details, undone=undone, kept=kept))
    if report.on_error != "stop":
        raise JobError("apply_partial", Msg("jobs.migrate.apply_failures", **details))
    raise JobError(
        "apply_partial",
        Msg("jobs.migrate.apply_partial", **counts, position=report.failed_position, error=report.error),
    )


def _raise_for_dry_run(report: ApplyReport) -> None:
    """Las claves a tablas que faltan (``missing_references``) no lo impiden: se eligen al aplicar."""
    if report.conflicts:
        raise JobError("target_conflict", Msg("jobs.migrate.target_conflict", tables=", ".join(report.conflicts)))
    if report.fk_blocking:
        pairs = ", ".join(
            f"{m['table']}.{m['column']} → {m['ref_table']}.{m['ref_column']}" for m in report.fk_mismatches
        )
        raise JobError("fk_type_mismatch", Msg("jobs.migrate.fk_blocking", pairs=pairs))
    if report.text is not None and report.text["exists"] is False:
        names = " / ".join(str(v) for v in (report.text["charset"], report.text["collation"]) if v)
        raise JobError("collation_missing", Msg("jobs.migrate.collation_missing", names=names))
    rejected = [key for key in report.long_keys if key["effect"] == "rejected"]
    if rejected:
        keys = ", ".join(f"{key['table']}.{key['key']} ({key['size']})" for key in rejected)
        raise JobError("key_too_long", Msg("jobs.migrate.key_too_long", keys=keys, limit=rejected[0]["limit"]))
    if report.objects:
        first = report.objects[0]
        raise JobError(
            "object_invalid",
            Msg(
                "jobs.migrate.object_invalid",
                count=len(report.objects),
                statement=first["statement"],
                error=first["error"],
            ),
        )
    invalid = [v["view"] for v in report.views if v["valid"] is False]
    if invalid:
        raise JobError("view_invalid", Msg("jobs.migrate.view_invalid", views=", ".join(invalid)))
