"""Carga bulk desde fichero con ``BulkCrud`` de util_bbdd (Fase 9, ADR-010); se ejecuta en el subproceso del job.

- ``bulk_insert|update|delete_from_df(df, tabla, dry_run=True, path_sql=dir)`` **escribe el SQL sin ejecutarlo**
  (una sentencia por fila, con los valores): es el modo seco y el artefacto ``outputs/sql/carga_<op>.sql``. Sin
  ``dry_run`` ni ``generar_sql`` util_bbdd ejecuta desde 5.0.0 (antes escribía el SQL sin ejecutar, G35): la web pasa
  siempre ``dry_run`` explícito, ``False`` al aplicar.
- Con ``ParallelOptions`` y un plan de más de un hilo la operación deja de ser atómica (una transacción por
  partición, G36). ``ParallelPlan.atomic`` (util_bbdd 4.5.0) lo dice en la vista previa; al cargar sin
  ``accept_non_atomic`` se pide ``require_atomic=True``, que fuerza un hilo aunque el plan haya cambiado.
- El fichero lo lee la web (``domain/uploads/files.py``) y llega aquí como ``DataFrame`` o como función que lo abre y
  da sus bloques (``Frames``): un CSV grande nunca está entero en memoria. La vista previa lo recorre por bloques
  (filas y coincidencias por PK) y genera el SQL solo de las primeras ``SQL_SAMPLE_ROWS`` filas; la carga sin plan
  paralelo usa ``bulk_*_from_chunks`` (una sola transacción, rechazos ``isolate`` incluidos). Con plan paralelo los
  bloques se juntan en un ``DataFrame`` (``bulk_*_from_df``; ``*_from_chunks`` no reparte en hilos).
- Progreso por lote y cancelación **entre lotes** (``on_progress``/``cancel_token``, util_bbdd 4.5.0, G1) con
  ``RunProgress``: util_bbdd deshace la transacción en curso y lanza ``OperationCancelledError``. En una carga de una
  sola transacción eso deshace **toda** la operación; en paralelo, las particiones terminadas quedan. ``result.json``
  lleva entonces ``cancelled``.
- ``last_operation_rows_committed`` (fiable desde util_bbdd 4.5.0, G37) da las filas **enviadas** y confirmadas
  (también las apartadas; un UPDATE o DELETE de una clave que no existe cuenta): es la cifra principal del resultado.
  El recuento del destino antes y después se mantiene como verificación (``verify``).
"""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal

from app.i18n import LocalizedError, Msg
from app.integrations.util_bbdd.compare import resolve_schema
from app.integrations.util_bbdd.dump import clean_message
from app.integrations.util_bbdd.progress import RunProgress, is_cancellation

Operation = Literal["insert", "update", "delete"]
logger = logging.getLogger(__name__)
SAMPLE_ROWS: Final = 20
#: Filas con las que se genera el SQL de la vista previa (D-1): con ficheros grandes, el SQL completo es inmanejable.
#: Salen del primer bloque (``CHUNK_ROWS`` de la web, 50 000 filas).
SQL_SAMPLE_ROWS: Final = 1_000
_PK_BATCH: Final = 500
_COMPOSITE_BATCH: Final = 200  # SQL Server admite 2100 parámetros por sentencia
SQL_FILE: Final = "carga_{op}.sql"
REJECTS_FILE: Final = "rechazos.csv"
AUDIT_FILE: Final = "carga.jsonl"


#: Abre el fichero y da sus bloques ``DataFrame`` (mismas columnas; al menos uno). Cada pasada lo vuelve a abrir.
Frames = Callable[[], Iterator[Any]]


class StructureChangedError(RuntimeError):
    """La tabla destino o el mapeo resuelto cambiaron desde la vista previa."""


class MatchesChangedError(RuntimeError):
    """Las filas del destino que coinciden por PK ya no son las confirmadas (update/delete)."""


class TableNotFoundError(LocalizedError, LookupError):
    """La tabla destino de la carga no existe."""


class FileInvalidError(LocalizedError, ValueError):
    """El fichero ya no valida contra la tabla destino (``reason``: los errores de validación)."""


@dataclass(frozen=True)
class Target:
    """Conexión destino: motor, ``conn_params`` preparados y schema."""

    db_type: str
    conn_params: dict[str, Any]
    schema: str | None


@dataclass(frozen=True)
class BulkOptions:
    """Qué se carga y cómo (las del asistente)."""

    table: str
    operation: Operation
    mapping: dict[str, str] = field(default_factory=dict)
    on_error: Literal["raise", "isolate"] = "raise"
    max_rejects: int | None = None
    parallel: bool = False
    chunk_size: int | None = None
    #: Al cargar sin aceptar que no sea atómica: util_bbdd fuerza un hilo (``ParallelOptions(require_atomic=True)``).
    require_atomic: bool = False
    #: Insert en PostgreSQL: ``OVERRIDING SYSTEM VALUE`` para columnas ``GENERATED ALWAYS AS IDENTITY`` (sin él, util_bbdd
    #: rechaza el fichero que las trae). SQL Server no lo necesita: util_bbdd pone ``IDENTITY_INSERT`` por su cuenta.
    override_identity: bool = False
    #: Insert terminado: ``BulkCrud.sync_pk_sequences`` lleva el contador de la PK al máximo de la tabla.
    sync_pk_sequences: bool = True
    #: Insert: la BD asigna los ids; util_bbdd quita del INSERT las columnas de PK autoincrementales/identity.
    exclude_autoincrement_pk: bool = False


def _parallel(options: BulkOptions) -> Any:
    from util_bbdd.bulk import ParallelOptions

    return ParallelOptions(mode="auto", require_atomic=options.require_atomic) if options.parallel else None


def _clean(message: str) -> str:
    """Mensaje del motor sin datos de filas: el saneado de util_bbdd (7.1.0, G68) y ``redact_values`` como defensa."""
    return clean_message(message) or ""


def _qualified(schema: str | None, table: str) -> str:
    return f"{schema}.{table}" if schema else table


def _resolve_mapping(frame_columns: list[str], table_columns: list[str], mapping: dict[str, str]) -> dict[str, Any]:
    """Columnas del fichero → columnas de la tabla (nombre real). Sin mapeo explícito, por nombre sin distinguir caja."""
    by_lower = {c.lower(): c for c in table_columns}
    resolved: dict[str, str] = {}
    unknown: list[str] = []
    missing_in_file = [c for c in mapping if c not in frame_columns]
    pairs = mapping.items() if mapping else ((c, c) for c in frame_columns)
    for source, target in pairs:
        if source not in frame_columns:
            continue
        real = by_lower.get(target.lower())
        if real is None:
            if mapping:
                unknown.append(target)
            continue
        resolved[source] = real
    ignored = [c for c in frame_columns if c not in resolved]
    return {"resolved": resolved, "unknown": unknown, "ignored": ignored, "missing_in_file": missing_in_file}


def _required_columns(table: Any) -> list[str]:
    """Columnas obligatorias en un INSERT: no nulas, sin valor por defecto ni autoincremento."""
    required: list[str] = []
    for column in table.columns:
        auto = column.autoincrement is True or (column.primary_key and column.autoincrement == "auto"
                                                and len(table.primary_key.columns) == 1)  # fmt: skip
        if not column.nullable and column.server_default is None and column.default is None and not auto:
            required.append(column.name)
    return required


def _count_matches(engine: Any, table: Any, keys: list[tuple[Any, ...]], pk: list[str]) -> int:
    """Filas **distintas** del destino cuya PK está en ``keys`` (por lotes; ``OR`` de ``AND`` si la PK es compuesta).

    Las claves se deduplican antes de partir en lotes: una clave repetida en el fichero en lotes distintos contaría
    la misma fila varias veces.
    """
    from sqlalchemy import and_, func, or_, select

    keys = list(dict.fromkeys(keys))
    if not keys:
        return 0
    columns = [table.c[name] for name in pk]
    total = 0
    batch = _PK_BATCH if len(pk) == 1 else _COMPOSITE_BATCH
    with engine.connect() as connection:
        for start in range(0, len(keys), batch):
            part = keys[start : start + batch]
            if len(pk) == 1:
                condition = columns[0].in_([k[0] for k in part])
            else:
                condition = or_(*(and_(*(c == v for c, v in zip(columns, k, strict=True))) for k in part))
            total += int(connection.execute(select(func.count()).select_from(table).where(condition)).scalar_one())
    return total


def _count(engine: Any, table: Any) -> int:
    from sqlalchemy import func, select

    with engine.connect() as connection:
        return int(connection.execute(select(func.count()).select_from(table)).scalar_one())


def _frame_records(frame: Any, limit: int) -> list[list[str | None]]:
    rows: list[list[str | None]] = []
    for row in frame.head(limit).itertuples(index=False):
        rows.append([None if v != v else str(v)[:200] for v in row])  # NaN != NaN
    return rows


def _frames(source: Any) -> Frames:
    """``source`` como ``Frames``: un ``DataFrame`` es un solo bloque."""
    if callable(source):
        return source  # type: ignore[no-any-return]
    return lambda: iter([source])


def _close(chunks: Iterator[Any]) -> None:
    close = getattr(chunks, "close", None)
    if close is not None:
        close()


def _first(frames: Frames) -> Any:
    """Primer bloque (da las columnas y la muestra) sin leer el resto del fichero."""
    chunks = frames()
    try:
        return next(chunks)
    finally:
        _close(chunks)


def _prepare(target: Target, frame: Any, options: BulkOptions) -> dict[str, Any]:
    """Resuelve el mapeo de las columnas de ``frame`` (el primer bloque) contra la tabla y valida.

    Devuelve lo que necesitan vista previa y carga; ``frame`` es ese bloque ya mapeado (``_mapped``).
    """
    from sqlalchemy import inspect
    from util_bbdd import SyncDatabaseManager
    from util_bbdd.bulk import BulkCrud

    manager = SyncDatabaseManager(target.db_type, target.conn_params, use_pool=False)
    engine = manager.get_sqlalchemy_engine()
    inspector = inspect(engine)
    schema = (
        resolve_schema("target", target.schema, list(inspector.get_schema_names()), inspector.dialect)
        if target.schema
        else None
    )
    crud = BulkCrud(engine, parallel=_parallel(options))
    try:
        table = crud.reflect_table(_qualified(schema, options.table))
    except Exception:
        manager.close()
        raise TableNotFoundError(Msg("integrations.bulk.table_not_found", table=options.table)) from None
    columns = [c.name for c in table.columns]
    pk = [c.name for c in table.primary_key.columns]
    mapping = _resolve_mapping(list(frame.columns), columns, options.mapping)
    errors: list[str] = []
    if mapping["unknown"]:
        errors.append(f"Columnas que no existen en la tabla: {', '.join(mapping['unknown'])}.")
    if mapping["missing_in_file"]:
        errors.append(f"Columnas del mapeo que no están en el fichero: {', '.join(mapping['missing_in_file'])}.")
    if not mapping["resolved"]:
        errors.append("Ninguna columna del fichero corresponde a la tabla.")
    loaded = set(mapping["resolved"].values())
    if options.operation == "insert":
        absent = [c for c in _required_columns(table) if c not in loaded]
        if absent:
            errors.append(f"Faltan columnas obligatorias: {', '.join(absent)}.")
    else:
        if not pk:
            errors.append("La tabla no tiene clave primaria: no se puede actualizar ni borrar por fichero.")
        elif missing_pk := [c for c in pk if c not in loaded]:
            errors.append(f"Falta la clave primaria en el fichero: {', '.join(missing_pk)}.")
        if options.operation == "update" and not (loaded - set(pk)):
            errors.append("No hay columnas que actualizar además de la clave primaria.")
    if options.operation == "insert" and options.exclude_autoincrement_pk and options.override_identity:
        errors.append(
            "«Que la BD asigne los ids» y «Conservar los valores de columnas identity» son incompatibles: elige una."
        )
    # util_bbdd las rechaza también en el modo seco (ValueError): mejor como error de validación, con la salida.
    sent = loaded - _excluded(table, options)
    if options.operation == "insert" and not options.override_identity and (always := _identity_always(table, sent)):
        errors.append(
            f"Columnas GENERATED ALWAYS AS IDENTITY: {', '.join(always)}. Activa «Conservar los valores de columnas "
            "identity» o ponlas en «(no cargar)» para que las asigne la BD."
        )
    prepared = {
        "crud": crud, "manager": manager, "engine": engine, "table": table, "pk": pk,
        "schema": schema, "mapping": mapping, "errors": errors,
    }  # fmt: skip
    prepared["frame"] = _mapped(frame, prepared, options)
    return prepared


def _mapped(frame: Any, prepared: dict[str, Any], options: BulkOptions) -> Any:
    """Bloque con las columnas de la tabla (las del mapeo resuelto; en un borrado, solo la PK)."""
    resolved, pk = prepared["mapping"]["resolved"], prepared["pk"]
    mapped = frame[list(resolved)].rename(columns=resolved)
    if options.operation == "delete" and pk and not prepared["errors"]:
        mapped = mapped[pk]
    return mapped


def _mapped_chunks(frames: Frames, prepared: dict[str, Any], options: BulkOptions, rows: list[int]) -> Generator[Any]:
    """Bloques mapeados del fichero; ``rows[0]`` acumula las filas leídas."""
    chunks = frames()
    try:
        for chunk in chunks:
            rows[0] += len(chunk)
            yield _mapped(chunk, prepared, options)
    finally:
        _close(chunks)


def _scan(
    frames: Frames, prepared: dict[str, Any], options: BulkOptions, count_matches: bool
) -> tuple[int, int | None]:
    """Recorre el fichero por bloques: filas y, con ``count_matches``, coincidencias por PK en el destino.

    Las claves se deduplican dentro de cada bloque, no entre bloques (un fichero de millones de claves no cabe en
    memoria): una clave repetida en bloques distintos cuenta dos veces. Con un solo bloque el recuento es exacto.
    """
    rows = [0]
    matches = 0
    table, pk = prepared["table"], prepared["pk"]
    with closing(_mapped_chunks(frames, prepared, options, rows)) as chunks:
        for chunk in chunks:
            if count_matches:
                matches += _count_matches(prepared["engine"], table, _keys(chunk, pk), pk)
    return rows[0], matches if count_matches else None


def _keys(frame: Any, pk: list[str]) -> list[tuple[Any, ...]]:
    return [tuple(None if v != v else v for v in row) for row in frame[pk].itertuples(index=False)]


def structure_hash(prepared: dict[str, Any], options: BulkOptions) -> str:
    """Huella de lo que se cargará: operación, tabla, columnas y PK de la tabla y mapeo resuelto (no los datos)."""
    payload = json.dumps(
        [options.operation, prepared["schema"], options.table, [c.name for c in prepared["table"].columns],
         prepared["pk"], sorted(prepared["mapping"]["resolved"].items())]
    )  # fmt: skip
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_bulk_preview(
    target: Target, source: Any, options: BulkOptions, *, outputs_dir: Path, work_dir: Path
) -> dict[str, Any]:
    """Modo seco: validaciones, muestra, filas afectadas, plan paralelo y SQL generado (sin tocar el destino).

    ``source`` es un ``DataFrame`` o ``Frames``. Las columnas, la muestra y el SQL salen del primer bloque (el SQL, de
    sus primeras ``SQL_SAMPLE_ROWS`` filas: ``sql_sample_rows`` lo dice si no es completo); filas y coincidencias, de
    recorrer el fichero entero.

    Raises:
        LookupError: La tabla no existe.
    """
    frames = _frames(source)
    prepared = _prepare(target, _first(frames), options)
    try:
        frame, crud, table, pk = prepared["frame"], prepared["crud"], prepared["table"], prepared["pk"]
        counting = _counts_pk(table, options, frame, pk) and not prepared["errors"]
        rows, matches = _scan(frames, prepared, options, counting)
        plan = crud.parallel_plan(options.operation, rows)
        sql_file: str | None = None
        sample = frame.head(SQL_SAMPLE_ROWS)
        sql_rows = len(sample) if rows > len(sample) else None
        if not prepared["errors"] and len(sample):
            table_name = _qualified(prepared["schema"], options.table)
            header = f"-- SQL de muestra: primeras {sql_rows} de {rows} filas\n" if sql_rows is not None else ""
            sql_file = _generate_sql(crud, sample, options, table_name, outputs_dir, work_dir, header=header)
        return {
            "table": options.table,
            "schema": prepared["schema"],
            "operation": options.operation,
            "rows": rows,
            "columns": list(frame.columns),
            "mapping": prepared["mapping"]["resolved"],
            "ignored_columns": prepared["mapping"]["ignored"],
            "primary_key": pk,
            "errors": prepared["errors"],
            "matches": matches,
            "target_rows": _count(prepared["engine"], table),
            "parallel": {"workers": plan.workers, "reasons": list(plan.reasons), "atomic": plan.atomic},
            "sample": _frame_records(frame, SAMPLE_ROWS),
            "sql_file": sql_file,
            "sql_sample_rows": sql_rows if sql_file else None,
            "structure_hash": structure_hash(prepared, options),
            "identity_always": (
                _identity_always(table, set(frame.columns) - _excluded(table, options))
                if options.operation == "insert"
                else []
            ),
            "autoincrement_pk": _autoincrement_pk(table),
        }
    finally:
        prepared["manager"].close()


def _call(crud: Any, options: BulkOptions, frame: Any, table: str, **kwargs: Any) -> None:
    if options.operation == "insert":
        crud.bulk_insert_from_df(
            frame, table, override_identity=options.override_identity,
            exclude_autoincrement_pk=options.exclude_autoincrement_pk, **kwargs,
        )  # fmt: skip
        return
    method = {"update": crud.bulk_update_from_df, "delete": crud.bulk_delete_from_df}[options.operation]
    method(frame, table, **kwargs)


def _stream(crud: Any, options: BulkOptions, chunks: Iterator[Any], table: str, **kwargs: Any) -> None:
    """Carga por bloques (``bulk_*_from_chunks``): una sola transacción, sin generar SQL ni plan paralelo."""
    if options.operation == "insert":
        crud.bulk_insert_from_chunks(
            chunks, table, override_identity=options.override_identity,
            exclude_autoincrement_pk=options.exclude_autoincrement_pk, **kwargs,
        )  # fmt: skip
        return
    method = {"update": crud.bulk_update_from_chunks, "delete": crud.bulk_delete_from_chunks}[options.operation]
    method(chunks, table, **kwargs)


def _autoincrement_pk(table: Any) -> list[str]:
    """Columnas de la PK que asigna la BD: el criterio de ``exclude_autoincrement_pk`` de util_bbdd (``is_identity_pk``,
    privado): ``autoincrement is True`` (MySQL/MariaDB ``AUTO_INCREMENT``, PostgreSQL ``SERIAL``) o con ``identity``.
    """
    return [
        c.name for c in table.primary_key.columns if c.autoincrement is True or getattr(c, "identity", None) is not None
    ]


def _excluded(table: Any, options: BulkOptions) -> set[str]:
    """Columnas que util_bbdd quitará del INSERT con ``exclude_autoincrement_pk``."""
    if options.operation == "insert" and options.exclude_autoincrement_pk:
        return set(_autoincrement_pk(table))
    return set()


def _counts_pk(table: Any, options: BulkOptions, frame: Any, pk: list[str]) -> bool:
    """Si se cuentan coincidencias por PK: el fichero la trae (un insert puede no traerla) y no se excluye."""
    return bool(pk) and set(pk) <= set(frame.columns) and not (set(pk) & _excluded(table, options))


def _identity_always(table: Any, columns: Iterable[str]) -> list[str]:
    """Columnas cargadas que son ``GENERATED ALWAYS AS IDENTITY`` (PostgreSQL): sin ``override_identity``, falla."""
    loaded = set(columns)
    return [
        c.name for c in table.columns if c.name in loaded and getattr(getattr(c, "identity", None), "always", False)
    ]


def _sync_pk(crud: Any, table: str) -> list[dict[str, Any]]:
    """Contador de la PK al máximo de la tabla (``sync_pk_sequences``): un resultado por columna, sin propagar errores."""
    return [
        # ``max_value`` se declara ``int``, pero el driver puede dar ``Decimal`` (Oracle): result.json es JSON.
        {"column": r.column_name, "status": r.status, "max_value": None if r.max_value is None else int(r.max_value),
         "error": _clean(r.error_msg) if r.error_msg else None}
        for r in crud.sync_pk_sequences([table])
    ]  # fmt: skip


def _generate_sql(
    crud: Any, frame: Any, options: BulkOptions, table_name: str, outputs_dir: Path, work_dir: Path, *, header: str = ""
) -> str:
    """SQL de la operación sin ejecutarla (``dry_run=True``), en ``outputs/sql/carga_<op>.sql`` (``header`` delante)."""
    work_dir.mkdir(parents=True, exist_ok=True)
    try:
        _call(crud, options, frame, table_name, dry_run=True, path_sql=work_dir)
        produced = sorted(work_dir.glob("*.sql"))
        target = outputs_dir / "sql" / SQL_FILE.format(op=options.operation)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as out:
            out.write(header.encode("utf-8"))
            for part in produced:
                out.write(part.read_bytes())
        return target.relative_to(outputs_dir).as_posix()
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def run_bulk(
    target: Target,
    source: Any,
    options: BulkOptions,
    *,
    expected_structure: str,
    outputs_dir: Path,
    expected_matches: int | None = None,
    progress: RunProgress | None = None,
) -> dict[str, Any]:
    """Vuelve a validar, exige la misma estructura y ejecuta la operación (``dry_run=False``).

    ``source`` es un ``DataFrame`` o ``Frames``. Sin plan paralelo carga por bloques (``bulk_*_from_chunks``); con él,
    junta los bloques en memoria. Con ``progress`` emite el avance por lote y para entre lotes si se cancela su token
    (``cancelled`` en el resultado).

    Returns:
        Resultado: filas del fichero, filas confirmadas según util_bbdd, coincidencias por PK, filas del destino antes y
        después y su verificación, rechazadas, plan paralelo y particiones (con errores saneados).

    Raises:
        StructureChangedError: La tabla o el mapeo cambiaron. ``MatchesChangedError``: en update/delete, las filas
            afectadas ya no son ``expected_matches`` (las confirmadas). ``FileInvalidError``: el fichero ya no valida.
    """
    frames = _frames(source)
    prepared = _prepare(target, _first(frames), options)
    try:
        if structure_hash(prepared, options) != expected_structure:
            raise StructureChangedError()
        if prepared["errors"]:
            raise FileInvalidError(Msg("integrations.bulk.file_invalid", reason="; ".join(prepared["errors"])))
        frame, table, pk, engine = prepared["frame"], prepared["table"], prepared["pk"], prepared["engine"]
        # Como en la vista previa: sin la PK en el fichero, o excluida, no se cuentan coincidencias.
        matches = _scan(frames, prepared, options, True)[1] if _counts_pk(table, options, frame, pk) else None
        if options.operation != "insert" and expected_matches is not None and matches != expected_matches:
            raise MatchesChangedError(f"{matches}")
        before = _count(engine, table)
        crud, sink = _bulk_crud(engine, options, outputs_dir)
        try:
            rows, error, cancelled = _load(crud, frames, prepared, options, progress)
        finally:
            sink.close()
        plan = crud.parallel_plan(options.operation, rows)
        # La carga ya está confirmada: si el recuento falla (p. ej. read_timeout de 30 s de MariaDB/MySQL en una
        # tabla grande), el resultado queda sin verificar (None) en lugar de dar la ejecución por fallida.
        after: int | None
        try:
            after = _count(engine, table)
        except Exception as exc:  # frontera del motor: solo el tipo, el mensaje puede llevar el host
            logger.warning("Recuento del destino tras la carga fallido", extra={"exc_type": type(exc).__name__})
            after = None
        parallel = crud.last_parallel_result
        partitions = [
            {"index": p.index, "rows": p.rows, "error": _clean(p.error) if p.error else None}
            for p in (parallel.partition_results if parallel else [])
        ]
        committed = crud.last_operation_rows_committed
        # Tras un insert con ids propios el contador se queda por detrás (PostgreSQL, Oracle): se lleva al máximo real.
        sync = options.operation == "insert" and options.sync_pk_sequences and not cancelled and error is None
        pk_sync = _sync_pk(crud, _qualified(prepared["schema"], options.table)) if sync else []
        complete = (
            not cancelled and error is None and crud.rows_rejected == 0 and not any(p["error"] for p in partitions)
        )
        return {
            "operation": options.operation,
            "table": options.table,
            "rows": rows,
            "committed": committed,
            "matches": matches,
            "target_rows_before": before,
            "target_rows_after": after,
            "verified": verify(options.operation, before, after, committed, matches)
            if complete and after is not None
            else None,
            "rejected": crud.rows_rejected,
            "error": error,
            "cancelled": cancelled,
            "parallel": {"workers": plan.workers, "reasons": list(plan.reasons), "atomic": plan.atomic},
            "partitions": partitions,
            "pk_sync": pk_sync,
        }
    finally:
        prepared["manager"].close()


def _bulk_crud(engine: Any, options: BulkOptions, outputs_dir: Path) -> tuple[Any, Any]:
    """``BulkCrud`` de la carga y su auditoría: rechazos y auditoría JSON Lines en ``outputs_dir``.

    Returns:
        ``(crud, sink)``; quien llama cierra ``sink`` al terminar la carga.
    """
    from util_bbdd.audit import JsonLinesAuditSink
    from util_bbdd.bulk import AuditOptions, BatchOptions, BulkCrud, RejectOptions

    rejects = outputs_dir / "rejects" / REJECTS_FILE
    audit_path = outputs_dir / "audit" / AUDIT_FILE
    for folder in (rejects.parent, audit_path.parent):
        folder.mkdir(parents=True, exist_ok=True)
    sink = JsonLinesAuditSink(audit_path)
    crud = BulkCrud(
        engine,
        batch=BatchOptions(chunk_size=options.chunk_size),
        audit=AuditOptions(sink=sink, warn_if_disabled=False),
        rejects=RejectOptions(
            on_error=options.on_error,
            csv_path=rejects if options.on_error == "isolate" else None,
            max_rejects=options.max_rejects if options.on_error == "isolate" else None,
        ),
        parallel=_parallel(options),
    )
    return crud, sink


def _load(
    crud: Any, frames: Any, prepared: dict[str, Any], options: BulkOptions, progress: RunProgress | None
) -> tuple[int, str | None, bool]:
    """Ejecuta la carga. Un fallo o una cancelación no se propagan: el resultado los cuenta.

    Returns:
        ``(filas leídas del fichero, error saneado o None, cancelada)``.
    """
    import pandas as pd

    table_name = _qualified(prepared["schema"], options.table)
    tracking = {"on_progress": progress, "cancel_token": progress.token if progress is not None else None}
    rows = [0]
    try:
        if options.parallel:  # el reparto en hilos necesita el DataFrame entero (acotado por bulk_max_rows)
            with closing(_mapped_chunks(frames, prepared, options, rows)) as chunks:
                whole = pd.concat(list(chunks), ignore_index=True)
            _call(crud, options, whole, table_name, dry_run=False, **tracking)
        else:
            with closing(_mapped_chunks(frames, prepared, options, rows)) as chunks:
                _stream(crud, options, chunks, table_name, **tracking)
    except Exception as exc:  # fallo o cancelación: el resultado lo cuenta (filas antes/después)
        if is_cancellation(exc):
            return rows[0], None, True
        return rows[0], _clean(str(exc.__cause__ or exc)), False
    return rows[0], None, False


def verify(operation: Operation, before: int, after: int, committed: int, matches: int | None) -> bool | None:
    """Si el recuento del destino cuadra con lo que util_bbdd dice haber confirmado (G37: se mantiene como defensa).

    Solo tiene sentido en una carga completa (sin rechazos, error ni particiones fallidas): insert crece en
    ``committed``; delete decrece en ``matches`` (las filas distintas del destino con esas claves; ``committed`` cuenta
    también claves que no existen); update no cambia el número de filas. ``None``: no se puede comprobar.
    """
    if operation == "insert":
        return after - before == committed
    if operation == "delete":
        return None if matches is None else before - after == matches
    return after == before
