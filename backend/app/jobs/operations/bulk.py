"""``bulk_preview`` y ``bulk_apply``: carga bulk desde fichero con util_bbdd como ejecuciones (Fase 9, ADR-010)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

from app.core.errors import AppError
from app.db.models import Run, User
from app.db.session import new_session
from app.domain.projects.service import get_membership, get_project_connection
from app.domain.runs.bulks import PREVIEW_PATH, RESULT_PATH, load_preview, project_upload, target_changed
from app.domain.runs.operations import BulkApplyParams, BulkPreviewParams
from app.domain.uploads.errors import UploadContentError
from app.domain.uploads.files import Kind, ReadOptions, iter_frames, parse_kind
from app.domain.uploads.service import upload_file
from app.i18n import Msg
from app.integrations.util_bbdd.bulk import (
    BulkOptions,
    FileInvalidError,
    Frames,
    MatchesChangedError,
    StructureChangedError,
    TableNotFoundError,
    Target,
    build_bulk_preview,
    run_bulk,
)
from app.integrations.util_bbdd.compare import SchemaNotFoundError
from app.integrations.util_bbdd.isolated import classify
from app.integrations.util_bbdd.progress import RunProgress
from app.jobs.context import JobContext, JobError
from app.jobs.operations.documentation import library_msg

#: Con plan paralelo de más de un hilo la carga junta el fichero en memoria: por encima de este tamaño la vista previa
#: lo avisa (D-4).
PARALLEL_MEMORY_WARNING_BYTES: Final = 200 * 1024 * 1024


def _options(params: BulkPreviewParams, *, require_atomic: bool = False) -> BulkOptions:
    return BulkOptions(
        table=params.table,
        operation=params.operation,
        mapping=dict(params.mapping),
        on_error=params.on_error,
        max_rejects=params.max_rejects,
        parallel=params.parallel,
        chunk_size=params.chunk_size,
        require_atomic=require_atomic,
        override_identity=params.override_identity,
        sync_pk_sequences=params.sync_pk_sequences,
        exclude_autoincrement_pk=params.exclude_autoincrement_pk,
        disable_indexes=params.disable_indexes,
        verify_counts=params.verify_counts,
        timezone_policy=params.timezone_policy,
    )


def _job_error(exc: Exception) -> JobError:
    if isinstance(exc, JobError):
        return exc
    if isinstance(exc, UploadContentError):
        return JobError("invalid_file", exc.detail or exc.title)
    if isinstance(exc, SchemaNotFoundError | TableNotFoundError):
        return JobError("invalid_params", exc.msg)
    if isinstance(exc, FileInvalidError):  # antes llegaba como ``invalid_config`` genérico: mismo código, con el motivo
        return JobError("invalid_config", exc.msg)
    code = classify(exc)
    return JobError(code, library_msg(code, exc))


def _write(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def _source(ctx: JobContext, params: BulkPreviewParams) -> tuple[Path, Kind, dict[str, Any]]:
    """Fichero de la carga (ruta, tipo) y datos que fija la vista previa: id de la conexión y huella del fichero."""
    with new_session() as db:
        run = db.get(Run, ctx.run_id)
        if run is None:
            raise JobError("invalid_params", Msg("jobs.run_gone"))
        upload = project_upload(db, run.project, params.upload)
        if upload is None:
            raise JobError("invalid_params", Msg("jobs.bulk.upload_gone"))
        try:
            link = get_project_connection(db, run.project, params.target_connection)
        except AppError:
            raise JobError("invalid_params", Msg("jobs.bulk.target_gone")) from None
        fixed = {
            "target_connection_id": link.connection_id,
            "upload_sha256": upload.sha256,
            "upload_filename": upload.filename,
        }
        return upload_file(upload, ctx.settings), parse_kind(upload.kind), fixed


def _frames(ctx: JobContext, params: BulkPreviewParams, path: Path, kind: Kind) -> Frames:
    """Bloques del fichero (la integración lo recorre de 2 a 3 veces: columnas, recuento y carga).

    Un CSV, un ``.csv.gz`` o un Parquet se vuelven a abrir en cada pasada (por bloques, nunca enteros). Un Excel se lee entero de todos modos: se lee
    una vez y las pasadas siguientes reutilizan el ``DataFrame`` (medido el 2026-12-11: cada lectura de 100 000 filas
    son 5 s, el 92-94 % de la ejecución). Nadie lo modifica: la integración trabaja sobre las columnas mapeadas, una
    copia.
    """
    options = ReadOptions(sheet=params.sheet, delimiter=params.delimiter, encoding=params.encoding)
    max_rows = ctx.settings.bulk_max_rows
    if kind != "xlsx":
        return lambda: iter_frames(path, kind, options, max_rows=max_rows)
    read: list[Any] = []

    def frames() -> Iterator[Any]:
        if not read:
            read.extend(iter_frames(path, kind, options, max_rows=max_rows))
        return iter(read)

    return frames


def run_preview(ctx: JobContext) -> None:
    params = BulkPreviewParams.model_validate(ctx.params)
    ctx.progress("preparing", "Leyendo el fichero")
    path, kind, fixed = _source(ctx, params)
    db_type, conn_params = ctx.connection_params(params.target_connection)
    ctx.progress("running", f"Validando contra «{params.table}» y generando el SQL")
    try:
        preview = build_bulk_preview(
            Target(db_type, conn_params, params.target_schema), _frames(ctx, params, path, kind), _options(params),
            outputs_dir=ctx.run_dir / "outputs", work_dir=ctx.run_dir / "work",
        )  # fmt: skip
    except Exception as exc:  # frontera de util_bbdd/pandas: el log solo lleva el tipo
        ctx.logger.error("Vista previa de carga fallida", extra={"exc_type": type(exc).__name__})
        raise _job_error(exc) from None
    preview.update(fixed, target_engine=db_type)
    # Solo un UPDATE/DELETE con plan de más de un hilo junta el fichero en memoria (``_load``); lo demás va por bloques.
    preview["memory_warning"] = (
        params.operation != "insert"
        and params.parallel
        and preview["parallel"]["workers"] > 1
        and path.stat().st_size > PARALLEL_MEMORY_WARNING_BYTES
    )
    _write(ctx.run_dir / PREVIEW_PATH, preview)
    problems = f", {len(preview['errors'])} errores de validación" if preview["errors"] else ""
    ctx.progress("reporting", f"{preview['rows']} filas en el fichero{problems}", 100)


def _recheck(ctx: JobContext, params: BulkApplyParams) -> tuple[BulkPreviewParams, dict[str, Any]]:
    """Vuelve a comprobar en el worker permiso, rol owner, vista previa, fichero y destino."""
    with new_session() as db:
        run = db.get(Run, ctx.run_id)
        user = db.get(User, run.user_id) if run and run.user_id else None
        if run is None or user is None or not user.is_active or not user.can("data.write"):
            raise JobError("forbidden", Msg("jobs.no_permission_for", action=Msg("jobs.action.write_data")))
        try:
            membership = get_membership(db, user, ctx.project_id)
        except AppError:
            raise JobError("forbidden", Msg("jobs.not_member")) from None
        if membership.role != "owner":
            raise JobError("forbidden", Msg("jobs.owner_only_for", action=Msg("jobs.action.bulk")))
        preview_run = db.get(Run, params.preview_run)
        if preview_run is None or preview_run.project_id != ctx.project_id:
            raise JobError("invalid_params", Msg("jobs.preview_gone"))
        try:
            preview = load_preview(db, preview_run, ctx.settings)
        except AppError:
            raise JobError("invalid_params", Msg("jobs.preview_unavailable")) from None
        changed = target_changed(db, run.project, preview_run.params, preview)
        if changed:
            raise JobError("preview_changed", changed)
        preview_params = BulkPreviewParams.model_validate(preview_run.params)
        link = get_project_connection(db, run.project, preview_params.target_connection)
        if link.connection.read_only:
            raise JobError("forbidden", Msg("jobs.target_read_only"))
        if link.connection.db_type != preview["target_engine"]:
            raise JobError("invalid_params", Msg("jobs.target_engine_changed", engine=preview["target_engine"]))
        return preview_params, preview


def run_apply(ctx: JobContext) -> None:
    params = BulkApplyParams.model_validate(ctx.params)
    ctx.progress("preparing", "Comprobando permiso, vista previa, fichero y destino")
    preview_params, preview = _recheck(ctx, params)
    if ctx.cancel_requested():  # pedida mientras se comprobaba: aún no se ha tocado el destino
        raise JobError("cancelled", Msg("jobs.cancelled_before_write"))
    path, kind, _ = _source(ctx, preview_params)
    db_type, conn_params = ctx.connection_params(preview_params.target_connection)
    ctx.progress("running", f"{preview['operation'].upper()} de {preview['rows']} filas en «{preview['table']}»")
    # Cancelar para entre lotes (util_bbdd 4.5.0, G1): en una sola transacción se deshace la carga entera.
    # Por bloques util_bbdd no sabe cuántas filas hay (total=None): las contó la vista previa (mismo fichero, SHA-256).
    progress = RunProgress(
        lambda message, pct: ctx.progress("running", message, pct), ctx.cancel_requested, ["rows"], {"rows": "Filas"},
        total=preview["rows"],
    )  # fmt: skip
    try:
        result = run_bulk(
            Target(db_type, conn_params, preview_params.target_schema), _frames(ctx, preview_params, path, kind),
            # Sin aceptar que no sea atómica, util_bbdd lo garantiza aunque su plan haya cambiado (G36).
            _options(preview_params, require_atomic=not params.accept_non_atomic),
            expected_structure=preview["structure_hash"], outputs_dir=ctx.run_dir / "outputs",
            expected_matches=params.confirm_rows, expected_rows=preview["rows"], progress=progress,
        )  # fmt: skip
    except StructureChangedError:
        raise JobError("preview_changed", Msg("jobs.bulk.structure_changed")) from None
    except MatchesChangedError as exc:
        raise JobError(
            "preview_changed", Msg("jobs.bulk.matches_changed", matches=str(exc), confirmed=params.confirm_rows)
        ) from None
    except Exception as exc:  # frontera de util_bbdd
        ctx.logger.error("Carga fallida", extra={"exc_type": type(exc).__name__})
        raise _job_error(exc) from None
    _write(ctx.run_dir / RESULT_PATH, result)
    before, after = result["target_rows_before"], result["target_rows_after"]
    changed = None if before is None or after is None else abs(after - before)
    ctx.logger.info(
        "Carga",
        extra={
            "operation": result["operation"], "rows": result["rows"], "committed": result["committed"],
            "changed": changed, "applied": applied_rows(result), "verified": result["verified"],
        },
    )  # fmt: skip
    failed = [p["index"] for p in result["partitions"] if p["error"]]
    if result["cancelled"]:
        if result["committed"]:
            raise JobError("cancelled", Msg("jobs.bulk.cancelled_kept", committed=result["committed"]))
        raise JobError("cancelled", Msg("jobs.bulk.cancelled_rolled_back"))
    if result["error"]:
        raise JobError("bulk_failed", Msg("jobs.bulk.failed", error=result["error"]))
    if failed:
        raise JobError("bulk_partial", Msg("jobs.bulk.partial", partitions=len(failed)))
    ctx.progress("reporting", result_message(result), 100)


#: Participio de cada operación para el mensaje final.
_DONE: Final[dict[str, str]] = {
    "insert": "insertadas", "update": "actualizadas (enviadas sin rechazo)", "delete": "borradas",
}  # fmt: skip


def applied_rows(result: dict[str, Any]) -> int:
    """Filas que la carga cambió en el destino.

    ``committed`` de util_bbdd cuenta las filas enviadas, también las apartadas (G37): en un insert o un borrado manda
    el recuento de la tabla; en una actualización, que no cambia el recuento, las enviadas menos las apartadas
    (incluye las claves que no existían). Sin recuentos (``verify_counts`` desactivado, o ``target_rows_after`` None
    porque falló el posterior), las enviadas menos las apartadas; en un borrado, como mucho ``matches`` (las filas
    del destino con esas claves, contadas por PK justo antes de borrar): las claves que no existían no borran nada.
    """
    if result["target_rows_before"] is None or result["target_rows_after"] is None:
        sent = int(result["committed"] or 0) - int(result["rejected"] or 0)
        matches = result.get("matches")
        return min(sent, int(matches)) if result["operation"] == "delete" and matches is not None else sent
    if result["operation"] == "insert":
        return int(result["target_rows_after"]) - int(result["target_rows_before"])
    if result["operation"] == "delete":
        return int(result["target_rows_before"]) - int(result["target_rows_after"])
    return int(result["committed"] or 0) - int(result["rejected"] or 0)


def result_message(result: dict[str, Any]) -> str:
    """Mensaje final de una carga terminada: filas aplicadas, apartadas y aviso si todas se apartaron."""
    operation = result["operation"].upper()
    rejected = int(result["rejected"] or 0)
    if result["rows"] and rejected == result["rows"]:
        return f"{operation} terminado sin cargar ninguna fila: las {rejected} se apartaron en rechazos.csv"
    extra = f", {rejected} filas apartadas en rechazos.csv" if rejected else ""
    # G37: el recuento del destino se mantiene como verificación de lo que util_bbdd dice haber confirmado.
    check = "; el recuento del destino no cuadra: revisa el resultado" if result["verified"] is False else ""
    if not result.get("verify_counts", True):
        check = "; sin comprobar el recuento del destino (desactivado en la vista previa)"
    elif result["target_rows_after"] is None:
        check = "; no se pudo contar el destino tras la carga (¿read_timeout de la conexión?): compruébalo en la tabla"
    sync_errors = [s["error"] or s["status"] for s in result.get("pk_sync", []) if s["status"] == "error"]
    sync = f"; no se pudo ajustar el contador de la PK: {sync_errors[0]}" if sync_errors else ""
    failed_indexes = [i["index"] for i in result.get("index_results", []) if i["action"] == "failed"]
    indexes = f"; {len(failed_indexes)} índices sin reconstruir: revisa el resultado" if failed_indexes else ""
    done = _DONE[result["operation"]]
    return f"{operation} terminado: {applied_rows(result)} filas {done}{extra}{check}{sync}{indexes}"
