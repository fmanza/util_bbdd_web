"""Volcado de datos con util_bbdd (Fase 8, ADR-009); se ejecuta dentro del subproceso del job.

- ``DumpOrchestrator(DumpConfig(...)).run() -> DumpResult``: copia filas tabla a tabla en orden de FK, con las
  constraints del destino **desactivadas** durante la carga (SQL Server, Oracle, PostgreSQL, MySQL/MariaDB; SQLite no
  las toca). Transaccional por tabla, *best-effort* entre tablas.
- ``build_preview`` toma de ``DumpOrchestrator.plan()`` (util_bbdd 4.4.0, G29) el orden de carga, los ciclos y las
  columnas por tabla, con el mismo ``DumpConfig`` que el volcado (``_config``), y añade los recuentos de filas.
- ``DumpConfig.truncate_target`` es ``False`` por defecto desde util_bbdd 5.0.0 (antes ``True``, G30); la web lo pasa
  siempre explícito, desactivado por defecto y con la confirmación «VACIAR».
- Desde util_bbdd 4.4.0, ``on_error="isolate"`` aparta también la PK duplicada en Oracle (G32) y SQLite → SQLite carga
  las fechas guardadas como texto ISO (G33): la vista previa ya no avisa de ninguno de los dos.
- ``TableDumpResult.error_msg`` y ``ConstraintResult.error_msg`` llegan saneados desde util_bbdd 4.4.0 (G34); la web
  se sigue quedando con la primera línea y enmascara los valores conocidos (``clean_message``, ``redact_values``) como
  defensa, que además cubre el ``error_msg`` de los contadores PK, que util_bbdd no sanea.
- Progreso por tabla y por lote y cancelación **entre lotes** (``run(on_progress=, cancel_token=)``, util_bbdd 4.4.0,
  G1) con ``DumpProgress``: util_bbdd deshace la tabla en curso, reactiva constraints e índices y lanza
  ``OperationCancelledError`` sin ``DumpResult``; ``result.json`` lleva entonces ``cancelled`` y las tablas terminadas.
- Si alguna constraint no se reactiva o el proceso muere, queda ``constraints_journal.json`` en ``output_dir`` (la
  carpeta ``work`` del run, que entonces se conserva) y ``restore_constraints`` las reactiva después (G31).
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

from app.integrations.util_bbdd.compare import resolve_schema
from app.integrations.util_bbdd.engine import sync_engine
from app.integrations.util_bbdd.excel_reports import write_dump_preview_report
from app.integrations.util_bbdd.progress import RunProgress, is_cancellation
from app.integrations.util_bbdd.sql import MAX_ENGINE_MESSAGE
from app.integrations.util_bbdd.table_filter import build_table_filter, filter_summary

#: Diario de constraints de util_bbdd en ``DumpConfig.output_dir`` (4.4.0, G31; solo SQL Server, PostgreSQL y Oracle).
JOURNAL_FILE: Final = "constraints_journal.json"
RESULT_FILE: Final = "result.json"
AUDIT_FILE: Final = "volcado.jsonl"
REJECTS_FILE: Final = "rechazos.csv"
REPORT_FILE: Final = "volcado.xlsx"


class UnknownTablesError(LookupError):
    """Tablas pedidas que no existen en el origen."""

    def __init__(self, tables: list[str]) -> None:
        super().__init__(", ".join(tables))
        self.tables = tables


class NoMatchingTablesError(LookupError):
    """Ninguna tabla del origen casa con los patrones del filtro (util_bbdd 5.9.0)."""


class PreviewChangedError(RuntimeError):
    """La estructura del volcado (tablas, columnas, orden) cambió desde la vista previa."""


@dataclass(frozen=True)
class Endpoint:
    """Un lado del volcado: motor, ``conn_params`` preparados y schema."""

    db_type: str
    conn_params: dict[str, Any]
    schema: str | None


@dataclass(frozen=True)
class DumpOptions:
    """Opciones del volcado que expone el formulario (el resto, valores por defecto de util_bbdd)."""

    tables: tuple[str, ...] = ()
    #: Filtro por patrones (util_bbdd 5.9.0), separados por comas; incompatible con ``tables`` (lo valida el formulario).
    table_include: str | None = None
    table_exclude: str | None = None
    truncate_target: bool = False
    on_error: Literal["raise", "isolate"] = "raise"
    max_rejects: int | None = None
    chunk_size: int = 5000
    max_parallel_tables: int = 1
    manage_indexes: Literal["none", "secondary", "all"] = "none"
    #: W-04: rangos de PK en paralelo por tabla (``"1"`` = sin particionar) y cadencia de commit (``None`` = por tabla)
    parallel_pk_ranges: Literal["1", "auto"] = "1"
    commit_every_n_chunks: int | None = None
    sync_pk_sequences: bool = True
    #: Idioma del informe Excel (util_bbdd 5.10.0): ``es`` o ``en``
    locale: Literal["es", "en"] = "es"
    #: Recuento de la vista previa (util_bbdd 9.1.0, D-03): ``COUNT(*)`` o estadísticas del catálogo
    row_count: Literal["exact", "estimate"] = "exact"
    #: util_bbdd 9.1.0 (W-B5): copia en el servidor, tope de MiB por lote, tipos y políticas de valores
    server_side_copy: Literal["off", "auto"] = "off"
    #: util_bbdd 9.10.0: leer todas las tablas del origen en el mismo momento
    read_consistency: Literal["off", "snapshot"] = "off"
    max_chunk_mb: int | None = None
    type_check: Literal["warn", "strict", "off"] = "warn"
    profile_data: bool = False
    timezone_policy: Literal["naive", "utc", "offset_text"] = "naive"
    empty_string_policy: Literal["null", "space", "error"] = "null"
    nan_policy: Literal["null", "error", "keep"] = "null"
    zero_date_policy: Literal["error", "null"] = "error"
    unsupported_columns: Literal["error", "skip", "as_text"] = "error"
    bfile_mode: Literal["path", "content", "skip"] = "path"


def parse_tables(raw: str | None) -> tuple[str, ...]:
    """``"a, b ,c"`` → ``("a", "b", "c")``; vacío = todas las tablas."""
    return tuple(t.strip() for t in (raw or "").split(",") if t.strip())


# --- vista previa ------------------------------------------------------------------------------------------------


def _config(
    source_engine: Any,
    target_engine: Any,
    source_schema: str | None,
    target_schema: str | None,
    tables: list[str],
    options: DumpOptions,
    rejects: Path,
    **extra: Any,
) -> Any:
    """``DumpConfig`` del volcado; la vista previa (``plan()``) y el volcado (``run()``) usan el mismo.

    ``rejects`` es el CSV de rechazos con ``on_error="isolate"`` (``DumpConfig`` lo exige; ``plan()`` no lo escribe).
    """
    from util_bbdd.dump import DumpConfig

    return DumpConfig(
        source_engine=source_engine,
        target_engine=target_engine,
        source_schema=source_schema,
        target_schema=target_schema,
        tables=tables if options.tables else None,
        table_filter=None if options.tables else build_table_filter(options.table_include, options.table_exclude),
        chunk_size=options.chunk_size,
        truncate_target=options.truncate_target,
        max_parallel_tables=options.max_parallel_tables,
        manage_indexes=False if options.manage_indexes == "none" else options.manage_indexes,
        parallel_pk_ranges="auto" if options.parallel_pk_ranges == "auto" else 1,
        commit_every_n_chunks=options.commit_every_n_chunks,
        sync_pk_sequences=options.sync_pk_sequences,
        on_error=options.on_error,
        rejects_csv_path=rejects if options.on_error == "isolate" else None,
        max_rejects=options.max_rejects if options.on_error == "isolate" else None,
        locale=options.locale,
        server_side_copy=options.server_side_copy,
        read_consistency=options.read_consistency,
        max_chunk_bytes=options.max_chunk_mb * 1024 * 1024 if options.max_chunk_mb else None,
        type_check=options.type_check,
        profile_data=options.profile_data,
        timezone_policy=options.timezone_policy,
        empty_string_policy=options.empty_string_policy,
        nan_policy=options.nan_policy,
        zero_date_policy=options.zero_date_policy,
        unsupported_columns=options.unsupported_columns,
        bfile_mode=options.bfile_mode,
        **extra,
    )


def _count(engine: Any, table: str, schema: str | None) -> int:
    from sqlalchemy import func, select
    from sqlalchemy import table as sa_table

    with engine.connect() as connection:
        return int(connection.execute(select(func.count()).select_from(sa_table(table, schema=schema))).scalar_one())


def _estimated(engine: Any, tables: list[str], schema: str | None) -> dict[str, int]:
    """Filas de ``tables`` según las estadísticas del catálogo (util_bbdd 9.1.0, D-03); sin las que no tienen."""
    from util_bbdd.metadata import estimate_row_counts

    return {table: rows for table, rows in estimate_row_counts(engine, schema, tables).items() if rows is not None}


#: Avisos de ``DumpPlan`` que la vista previa ya muestra con sus propios datos (tablas sin destino, columnas
#: obligatorias, ciclos, constraints, notas por tabla); el resto va en ``warnings`` (util_bbdd 9.1.0, W-B5).
SHOWN_PLAN_WARNINGS: Final = frozenset(
    {
        "MISSING_TARGET",
        "REQUIRED_TARGET_COLUMNS",
        "FK_CYCLE",
        "CONSTRAINTS_NOT_MANAGED",
        "SKIPPED_COLUMNS",
        "OUTSIDE_REFERENCES",
    }
)


#: Hilos de los ``COUNT(*)`` de la vista previa (W-03): por lado, nunca más que el pool del engine de util_bbdd.
COUNT_WORKERS: Final = 4


def _counts(
    source_engine: Any,
    source_tables: list[str],
    src_schema: str | None,
    target_engine: Any,
    target_tables: list[str],
    dst_schema: str | None,
) -> tuple[dict[str, int], dict[str, int]]:
    """``COUNT(*)`` de las tablas de origen y destino en paralelo (hasta ``COUNT_WORKERS`` hilos por lado).

    Cada hilo toma una conexión del pool de su engine; con una tabla por lado no se abren hilos.
    """
    if len(source_tables) <= 1 and len(target_tables) <= 1:
        return (
            {t: _count(source_engine, t, src_schema) for t in source_tables},
            {t: _count(target_engine, t, dst_schema) for t in target_tables},
        )
    with (
        ThreadPoolExecutor(COUNT_WORKERS, thread_name_prefix="dump-count-src") as src_pool,
        ThreadPoolExecutor(COUNT_WORKERS, thread_name_prefix="dump-count-dst") as dst_pool,
    ):
        src = {t: src_pool.submit(_count, source_engine, t, src_schema) for t in source_tables}
        dst = {t: dst_pool.submit(_count, target_engine, t, dst_schema) for t in target_tables}
        return {t: f.result() for t, f in src.items()}, {t: f.result() for t, f in dst.items()}


def _source_tables(inspector: Any, schema: str | None, wanted: tuple[str, ...]) -> list[str]:
    """Tablas del origen (nombres del catálogo); si se piden, ordenadas como hace util_bbdd y sin distinguir caja."""
    available = list(inspector.get_table_names(schema=schema))
    if not wanted:
        return available
    by_lower = {name.lower(): name for name in available}
    missing = [t for t in wanted if t.lower() not in by_lower]
    if missing:
        raise UnknownTablesError(missing)
    return sorted({by_lower[t.lower()] for t in wanted})


def build_preview(
    source: Endpoint,
    target: Endpoint,
    options: DumpOptions,
    *,
    counts: bool = True,
    outputs_dir: Path | None = None,
) -> dict[str, Any]:
    """Vista previa (modo seco, solo lectura): orden por FK, ciclos, filas, columnas y avisos por tabla.

    Con ``options.row_count="estimate"`` las filas salen de las estadísticas del catálogo
    (``util_bbdd.metadata.estimate_row_counts``, 9.1.0) y solo se cuentan las tablas sin ellas; cada tabla dice en
    ``source_rows_estimated``/``target_rows_estimated`` si su número es estimado. Con ``counts=False`` no cuenta filas (``source_rows`` y ``target_rows`` quedan en ``None``): lo usa ``run_dump``,
    que solo necesita la huella, y se ahorra un ``COUNT(*)`` por tabla en cada lado (W-01). La huella no depende de
    las filas. Con ``outputs_dir`` escribe además el Excel en ``options.locale`` y dice en ``excel`` si se pudo.

    Raises:
        UnknownTablesError: Alguna tabla pedida no existe en el origen.
        NoMatchingTablesError: Ninguna tabla del origen casa con los patrones del filtro.
        SchemaNotFoundError: El schema no existe en un lado.
    """
    from sqlalchemy import inspect
    from util_bbdd.dump import DumpOrchestrator

    with (
        sync_engine(source.db_type, source.conn_params) as source_engine,
        sync_engine(target.db_type, target.conn_params) as target_engine,
    ):
        src_inspector = inspect(source_engine)
        src_schema = _resolve(src_inspector, "source", source.schema)
        dst_schema = _resolve(inspect(target_engine), "target", target.schema)
        tables = _source_tables(src_inspector, src_schema, options.tables)
        config = _config(source_engine, target_engine, src_schema, dst_schema, tables, options, Path(REJECTS_FILE))
        table_filter = config.table_filter
        if table_filter is not None and not any(table_filter.matches(name) for name in tables):
            raise NoMatchingTablesError()
        plan = DumpOrchestrator(config).plan()
        in_cycle = {t for component in plan.cycles for t in component}
        source_tables = [t.table_name for t in plan.tables]
        target_tables = [t.target_table for t in plan.tables if t.target_table is not None]
        source_estimated: dict[str, int] = {}
        target_estimated: dict[str, int] = {}
        if counts and options.row_count == "estimate":
            source_estimated = _estimated(source_engine, source_tables, src_schema)
            target_estimated = _estimated(target_engine, target_tables, dst_schema)
        source_rows, target_rows = (
            _counts(
                source_engine,
                [t for t in source_tables if t not in source_estimated],
                src_schema,
                target_engine,
                [t for t in target_tables if t not in target_estimated],
                dst_schema,
            )
            if counts
            else ({}, {})
        )
        # Estimadas donde el catálogo tiene estadísticas; el resto, contadas (D-03).
        source_rows |= source_estimated
        target_rows |= target_estimated
        rows: list[dict[str, Any]] = []
        # Posición en ``load_order``, también para las tablas sin destino (util_bbdd les da -1).
        for position, table in enumerate(plan.tables):
            entry: dict[str, Any] = {
                "table": table.table_name,
                "target_table": table.target_table,
                "position": position,
                "in_cycle": table.table_name in in_cycle,
                "source_rows": source_rows.get(table.table_name),
                "target_rows": target_rows.get(table.target_table) if table.target_table is not None else None,
                "source_rows_estimated": table.table_name in source_estimated,
                "target_rows_estimated": table.target_table in target_estimated,
                "skipped_columns": list(table.skipped_columns),
                "missing_target_columns": list(table.required_target_columns),
                "outside_references": list(table.outside_references),
            }
            rows.append(entry)
    data = {
        "source_engine": source.db_type,
        "target_engine": target.db_type,
        "source_schema": src_schema,
        "target_schema": dst_schema,
        "truncate_target": options.truncate_target,
        "read_consistency": options.read_consistency,
        "row_count": options.row_count,
        # util_bbdd 5.9.0: patrones con que se eligieron las tablas (las tablas ya van en ``structure_hash``)
        "filter": filter_summary(table_filter),
        "constraints_managed": plan.constraints_managed,
        "tables": rows,
        "cycles": [list(c) for c in plan.cycles],
        "load_order": list(plan.load_order),
        # util_bbdd 4.4.0/9.1.0: avisos del plan que la vista previa no muestra ya por su cuenta (tipos que no caben,
        # LOB a texto, zona horaria…); fuera de la huella. ``key`` y ``params``, para traducirlos al consultarlos.
        "warnings": [
            {"code": w.code, "table": w.table, "message": w.message, "key": w.key, "params": dict(w.params)}
            for w in plan.warnings
            if w.code not in SHOWN_PLAN_WARNINGS
        ],
    }
    # util_bbdd 9.1.0 (W-02): la huella del plan, para que ``run_dump`` la compruebe sin volver a planificar.
    fingerprint: str = plan.fingerprint()
    data["fingerprint"] = fingerprint
    data["structure_hash"] = structure_hash(fingerprint, src_schema, dst_schema)
    if outputs_dir is not None:
        data["excel"] = write_dump_preview_report(
            plan, outputs_dir, options.locale, source_rows=source_rows, target_rows=target_rows
        )
    return data


def structure_hash(fingerprint: str, source_schema: str | None, target_schema: str | None) -> str:
    """Huella de lo que se va a cargar: la de ``DumpPlan.fingerprint()`` (util_bbdd 7.1.0, G66: tablas, destino,
    columnas, orden y ciclos ordenados; no las filas) con los dos schemas, que el plan no lleva."""
    payload = json.dumps([fingerprint, source_schema, target_schema])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _resolve(inspector: Any, side: str, schema: str | None) -> str | None:
    if not schema:
        return None
    return resolve_schema(side, schema, list(inspector.get_schema_names()), inspector.dialect)


# --- volcado -----------------------------------------------------------------------------------------------------


class DumpProgress(RunProgress):
    """``on_progress`` del volcado (operación ``dump``): fases ``tables`` (una por tabla terminada) y ``rows`` (una por
    lote, con el ``COUNT(*)`` del origen como total).

    El porcentaje son las tablas terminadas más la parte escrita de la tabla del último lote; ``completed`` guarda las
    tablas terminadas, que son las que quedan cargadas si se cancela.
    """

    def __init__(
        self,
        report: Callable[[str, int | None], None],
        cancel_requested: Callable[[], bool],
        *,
        poll_seconds: float = 2.0,
    ) -> None:
        super().__init__(report, cancel_requested, ("tables", "rows"), poll_seconds=poll_seconds)
        self.completed: list[str] = []
        self._tables = 0

    def __call__(self, event: Any) -> None:
        if event.phase == "tables":
            self._tables = event.total or self._tables
            if event.current and event.message:
                self.completed.append(event.message)
        super().__call__(event)

    def percent(self, event: Any) -> int | None:
        if not self._tables:
            return None
        done = len(self.completed) + ((event.fraction or 0.0) if event.phase == "rows" else 0.0)
        return min(99, int(done * 100 / self._tables))

    def message(self, event: Any) -> str:
        tables = f"{len(self.completed)} de {self._tables} tablas"
        if event.phase == "rows" and event.message:
            rows = f"{event.current} de {event.total}" if event.total is not None else str(event.current)
            return f"Cargando {event.message}: {rows} filas ({tables})"
        return f"Volcado: {tables}"


def cancelled_result(preview: dict[str, Any], completed: list[str]) -> dict[str, Any]:
    """``result.json`` de un volcado cancelado: util_bbdd no devuelve ``DumpResult``; constan las tablas terminadas."""
    return {
        "load_order": preview["load_order"],
        "cycles": preview["cycles"],
        "report": False,
        "tables": [],
        "constraints": [],
        "pk_sync": [],
        "index_results": [],
        "cancelled": True,
        "completed_tables": list(completed),
    }


def run_dump(
    source: Endpoint,
    target: Endpoint,
    *,
    options: DumpOptions,
    expected_structure: str,
    outputs_dir: Path,
    work_dir: Path,
    progress: DumpProgress | None = None,
    reviewed: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Exige la misma estructura que la vista previa revisada y ejecuta ``DumpOrchestrator``.

    Con ``reviewed`` (la vista previa guardada) que lleva ``fingerprint`` (desde util_bbdd 9.1.0), ``run()`` comprueba
    la huella al planificar (``expected_fingerprint``, W-02): una sola planificación. Sin ella (vistas previas
    anteriores), se recalcula la vista previa sin recuentos y se compara ``structure_hash``, como antes.

    Returns:
        Resultado serializable (``result.json``): por tabla, constraints, contadores PK, orden y ciclos; si se canceló
        entre lotes (``progress.token``), ``cancelled_result``.

    Raises:
        PreviewChangedError: La estructura cambió desde la vista previa revisada.
    """
    from util_bbdd.audit import JsonLinesAuditSink

    if reviewed is not None and reviewed.get("fingerprint") and reviewed["structure_hash"] == expected_structure:
        preview = reviewed
    else:
        preview = build_preview(source, target, options, counts=False)
        if preview["structure_hash"] != expected_structure:
            raise PreviewChangedError(preview["structure_hash"])
    rejects = outputs_dir / "rejects" / REJECTS_FILE
    audit_path = outputs_dir / "audit" / AUDIT_FILE
    for folder in (rejects.parent, audit_path.parent, work_dir):
        folder.mkdir(parents=True, exist_ok=True)
    sink = JsonLinesAuditSink(audit_path)
    try:
        return _orchestrate(source, target, preview, options, sink, rejects, outputs_dir, work_dir, progress)
    finally:
        sink.close()
        # Con el diario pendiente (alguna constraint no se reactivó) la carpeta se conserva para restaurarlas.
        if not (work_dir / JOURNAL_FILE).exists():
            shutil.rmtree(work_dir, ignore_errors=True)


def _orchestrate(
    source: Endpoint,
    target: Endpoint,
    preview: dict[str, Any],
    options: DumpOptions,
    sink: Any,
    rejects: Path,
    outputs_dir: Path,
    work_dir: Path,
    progress: DumpProgress | None,
) -> dict[str, Any]:
    """``DumpOrchestrator`` con la configuración de la vista previa; mueve el Excel a ``outputs/excel``.

    Con ``preview["fingerprint"]``, ``run()`` replanifica una vez y, si el plan cambió, lanza ``DumpPlanChangedError``
    antes de escribir nada (``PreviewChangedError`` aquí).
    """
    from util_bbdd.dump import DumpOrchestrator, DumpPlanChangedError, DumpReportError

    with (
        sync_engine(source.db_type, source.conn_params) as source_engine,
        sync_engine(target.db_type, target.conn_params) as target_engine,
    ):
        config = _config(
            source_engine,
            target_engine,
            preview["source_schema"],
            preview["target_schema"],
            [t["table"] for t in preview["tables"]],
            options,
            rejects,
            output_dir=work_dir,
            audit_sink=sink,
        )
        try:
            result = DumpOrchestrator(config).run(
                on_progress=progress,
                cancel_token=progress.token if progress is not None else None,
                expected_fingerprint=preview.get("fingerprint"),
            )
            report_ok = True
        except DumpPlanChangedError as exc:
            source_schema, target_schema = preview["source_schema"], preview["target_schema"]
            raise PreviewChangedError(structure_hash(exc.actual, source_schema, target_schema)) from None
        except DumpReportError as exc:  # la carga terminó; solo falló el Excel
            result, report_ok = exc.result, False
        except Exception as exc:
            if not is_cancellation(exc):
                raise
            return cancelled_result(preview, progress.completed if progress is not None else [])
    if report_ok and result.report.exists():
        excel = outputs_dir / "excel" / REPORT_FILE
        excel.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(result.report), str(excel))
    return result_to_dict(result, report_ok)


def restore_constraints(target: Endpoint, journal: Path) -> dict[str, Any]:
    """Reactiva lo que un volcado interrumpido dejó desactivado (``util_bbdd.dump.restore_constraints``, G31).

    Es idempotente y util_bbdd borra el diario si todo se reactiva.

    Returns:
        ``constraints`` (por tabla o constraint, con el error saneado) y ``pending`` (el diario sigue: alguna falló).

    Raises:
        ValueError: El fichero no es un diario válido o es de otro motor.
    """
    from util_bbdd.dump import restore_constraints as restore

    with sync_engine(target.db_type, target.conn_params) as engine:
        results = restore(engine, journal)
    return {
        "constraints": [
            {
                "table": r.table_name,
                "constraint": r.constraint_name,
                "status": r.status,
                "error": clean_message(r.error_msg),
            }
            for r in results
        ],
        "pending": journal.exists(),
    }


#: Valores de filas que algunos motores ponen en la primera línea del error (G34): MySQL/MariaDB
#: ``Duplicate entry 'x' for key``/``Incorrect integer value: 'x'``, SQL Server ``duplicate key value is (x)``,
#: ``converting the varchar value 'x'`` y ``Truncated value: 'x'``, y PostgreSQL ``invalid input syntax for type
#: integer: "x"``. Se cambian por ``…``; los nombres de clave o columna se conservan.
_QUOTED_VALUE = re.compile(r"\b(entry|value:?)\s+'[^']*'", re.IGNORECASE)
_PAREN_VALUE = re.compile(r"\b(value is)\s+\([^)]*\)", re.IGNORECASE)
_DOUBLE_QUOTED_VALUE = re.compile(r'\b(invalid input (?:syntax|value) for [^:]+:)\s*"[^"]*"', re.IGNORECASE)


def redact_values(message: str) -> str:
    """Mensaje del motor sin los valores de las filas que lo provocaron."""
    message = _DOUBLE_QUOTED_VALUE.sub(r'\1 "…"', message)
    return _PAREN_VALUE.sub(r"\1 (…)", _QUOTED_VALUE.sub(r"\1 '…'", message))


def clean_message(message: str) -> str | None:
    """Mensaje de error para ``result.json``, sin datos de filas (G34).

    ``sanitize_error_message`` de util_bbdd (7.1.0, G68; la que ya aplicaban a sus propios ``error_msg`` el volcado
    desde 4.4.0 y bulk desde 7.1.0) deja la primera línea sin sentencia, parámetros ni URL y enmascara los valores que
    conoce. ``redact_values`` se mantiene encima como defensa: sus patrones son más amplios (cualquier ``value 'x'``).
    """
    from util_bbdd.exceptions import sanitize_error_message

    return redact_values(sanitize_error_message(message)[:MAX_ENGINE_MESSAGE]) or None


def result_to_dict(result: Any, report_ok: bool) -> dict[str, Any]:
    """``DumpResult`` serializable y sin datos de filas en los mensajes de error."""
    return {
        "load_order": list(result.load_order),
        "cycles": [list(c) for c in result.cycles_detected],
        "report": report_ok,
        # util_bbdd 9.10.0: cómo se leyó el origen en un mismo momento (``shared``/``single``); None = no se pidió
        "consistent_read": result.consistent_read,
        "tables": [
            {
                "table": t.table_name,
                "status": t.status,
                "source_rows": t.source_rows,
                "target_rows_before": t.target_rows_before,
                "target_rows_after": t.target_rows_after,
                "rows_rejected": t.rows_rejected,
                # util_bbdd 9.6.0: los calcula la librería (None si no se puede saber o no se pidió)
                "row_difference": t.row_difference,
                "server_copy": t.server_copy,
                "skipped_columns": list(t.skipped_columns),
                "position": t.load_order_position,
                "in_cycle": t.in_cycle,
                "error": clean_message(t.error_msg),
            }
            for t in result.table_results
        ],
        "constraints": [
            {
                "table": c.table_name,
                "constraint": c.constraint_name,
                "status": c.status,
                "error": clean_message(c.error_msg),
            }
            for c in result.constraint_results
        ],
        "pk_sync": [
            {
                "table": getattr(p, "table_name", ""),
                "status": str(getattr(p, "status", "")),
                "error": clean_message(str(getattr(p, "error_msg", "") or "")),
            }
            for p in (result.pk_sync_results or [])
        ],
        # Con ``manage_indexes``: un ``failed`` es un índice que el destino tenía y que ya no está o no se puede usar.
        "index_results": [
            {
                "table": i.table_name,
                "index": i.index_name,
                "action": i.action,
                "error": clean_message(i.error_msg) if i.error_msg else None,
            }
            for i in (getattr(result, "index_results", None) or [])
        ],
    }
