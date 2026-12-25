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
  paralelo usa ``bulk_*_from_chunks`` (una sola transacción, rechazos ``isolate`` incluidos). Solo con un plan
  paralelo de más de un hilo (y sin ``require_atomic``) los bloques se juntan en un ``DataFrame``
  (``bulk_*_from_df``; ``*_from_chunks`` no reparte en hilos): con un hilo juntarlos solo gastaría memoria (2,3× el
  CSV, medido el 2026-12-11) sin ganar tiempo.
- La carga cuenta de nuevo las coincidencias por PK solo en update/delete, donde decide (``MatchesChangedError``,
  ``verify``); en insert es informativo y ya lo contó la vista previa: medido, del 10 al 40 % de la carga.
- La vista previa da avisos de rendimiento (``performance_hints``, informativos; medidos el 2026-12-11 con 200 000
  filas): INSERT en SQL Server con pymssql (6 veces más lento que pyodbc; el UPDATE ya no, util_bbdd 7.2.0) y, sin
  «Paralelo», los hilos
  en que util_bbdd repartiría la carga (de 1,35 a 2,4 veces más rápida en MySQL, MariaDB y SQL Server). En un UPDATE,
  además, la estrategia que dará util_bbdd (``BulkPreview.update_strategy``, 7.2.0, G72): fila a fila sin el privilegio
  de la tabla temporal, privilegio sin comprobar o SQL Server sin ``OPENJSON``.
- «Desactivar índices» (W-15.2, util_bbdd 7.2.0, G71): solo insert por bloques. ``bulk_insert_from_chunks(
  disable_indexes="secondary")`` desactiva los índices secundarios no únicos antes del primer bloque y los reconstruye
  al terminar, dentro de la misma sesión; el resultado por índice sale de ``last_maintenance_result``. La vista previa
  avisa de lo que hará cada motor y, en Oracle, la carga deja antes ``sql/reconstruir_indices.sql`` por si el
  subproceso muere con los índices ``UNUSABLE``.
- El texto del fichero lo convierte ``BulkCrud`` al tipo de cada columna (util_bbdd 9.5.0, ``_execution``): la vista
  previa cuenta los textos que no son de ese tipo (``unconvertible``) y avisa de las fechas que pierden su zona.
- «Comprobar el recuento del destino» (``verify_counts``, activado por defecto, D12-5): ``COUNT(*)`` de la tabla en la
  vista previa y antes y después de la carga (``verify``). Es exacto y recorre la tabla: medido el 2026-12-15, 9 s en
  caliente y unos 30 s en frío con 23 M de filas en MariaDB. Sin él no hay recuentos (``None``) ni ``verified``; la
  vista previa avisa (``target_count_slow``) cuando su recuento tarda ``SLOW_COUNT_SECONDS`` o más.
- Progreso por lote y cancelación **entre lotes** (``on_progress``/``cancel_token``, util_bbdd 4.5.0, G1) con
  ``RunProgress``: util_bbdd deshace la transacción en curso y lanza ``OperationCancelledError``. En una carga de una
  sola transacción eso deshace **toda** la operación; en paralelo, las particiones terminadas quedan. ``result.json``
  lleva entonces ``cancelled``.
- ``last_operation_rows_committed`` (fiable desde util_bbdd 4.5.0, G37) da las filas **enviadas** y confirmadas
  (también las apartadas; un UPDATE o DELETE de una clave que no existe cuenta): es la cifra principal del resultado.
  El recuento del destino antes y después se mantiene como verificación (``verify``).
"""

from __future__ import annotations

import logging
import shutil
import time
from collections import Counter
from collections.abc import Callable, Generator, Iterable, Iterator
from contextlib import closing
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Final, Literal, cast

from app.i18n import LocalizedError, Msg
from app.integrations.util_bbdd.compare import resolve_schema
from app.integrations.util_bbdd.dump import clean_message
from app.integrations.util_bbdd.engine import create_sync_engine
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
REBUILD_FILE: Final = "sql/reconstruir_indices.sql"
REJECTS_FILE: Final = "rechazos.csv"
#: Recuento de la vista previa a partir del cual se avisa de que la comprobación del recuento es cara (``verify_counts``).
SLOW_COUNT_SECONDS: Final = 5.0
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
    #: Insert por bloques: índices secundarios no únicos desactivados durante la carga (W-15.2, G71).
    disable_indexes: bool = False
    #: Fechas con zona hacia una columna que no la guarda: la hora local que traen o la hora UTC (util_bbdd 9.5.0).
    timezone_policy: Literal["naive", "utc"] = "naive"
    #: ``COUNT(*)`` de la tabla en la vista previa y antes y después de la carga (``verify``); sin él, ``None``.
    verify_counts: bool = True


def _parallel(options: BulkOptions) -> Any:
    from util_bbdd.bulk import ParallelOptions

    return ParallelOptions(mode="auto", require_atomic=options.require_atomic) if options.parallel else None


def _execution(options: BulkOptions) -> Any:
    """Conversión del texto al tipo de la columna (util_bbdd 9.5.0): ``NA``, ``null``… son NULL solo en las columnas que
    no son de texto."""
    from util_bbdd.bulk import DEFAULT_NULL_MARKERS, ExecutionOptions

    return ExecutionOptions(null_markers=DEFAULT_NULL_MARKERS, timezone_policy=options.timezone_policy)


def _clean(message: str) -> str:
    """Mensaje del motor sin datos de filas: el saneado de util_bbdd (7.1.0, G68) y ``redact_values`` como defensa."""
    return clean_message(message) or ""


def _qualified(schema: str | None, table: str) -> str:
    return f"{schema}.{table}" if schema else table


#: Mensaje de cada problema de ``BulkPreview`` (``{columns}``: los nombres, separados por comas).
_ISSUE_MESSAGES: Final[dict[str, str]] = {
    "BULK_PREVIEW_UNKNOWN_COLUMNS": "Columnas que no existen en la tabla: {columns}.",
    "BULK_PREVIEW_MAPPING_NOT_IN_FRAME": "Columnas del mapeo que no están en el fichero: {columns}.",
    "BULK_PREVIEW_NO_COLUMNS": "Ninguna columna del fichero corresponde a la tabla.",
    "BULK_PREVIEW_MISSING_REQUIRED": "Faltan columnas obligatorias: {columns}.",
    "BULK_PREVIEW_NO_PRIMARY_KEY": "La tabla no tiene clave primaria: no se puede actualizar ni borrar por fichero.",
    "BULK_PREVIEW_MISSING_PRIMARY_KEY": "Falta la clave primaria en el fichero: {columns}.",
    "BULK_PREVIEW_NOTHING_TO_UPDATE": "No hay columnas que actualizar además de la clave primaria.",
    "BULK_PREVIEW_IDENTITY_CONFLICT": (
        "«Que la BD asigne los ids» y «Conservar los valores de columnas identity» son incompatibles: elige una."
    ),
    "BULK_PREVIEW_IDENTITY_ALWAYS": (
        "Columnas GENERATED ALWAYS AS IDENTITY: {columns}. Activa «Conservar los valores de columnas identity» o "
        "ponlas en «(no cargar)» para que las asigne la BD."
    ),
    "REPEATED_TARGET": "Varias columnas del fichero van a la misma columna de la tabla: {columns}. Deja solo una.",
}


def _issue_message(code: str, columns: list[str]) -> str:
    return _ISSUE_MESSAGES.get(code, code).format(columns=", ".join(columns))


def _repeated_targets(frame: Any, resolved: dict[str, str]) -> list[str]:
    """Columnas de la tabla a las que van varias del fichero, por la correspondencia o por un nombre repetido.

    ``BulkCrud`` se queda con la última sin avisar.
    """
    targets = Counter(resolved[name] for name in frame.columns if name in resolved)
    return [name for name, times in targets.items() if times > 1]


def _count(engine: Any, table: Any) -> int:
    from sqlalchemy import func, select

    with engine.connect() as connection:
        return int(connection.execute(select(func.count()).select_from(table)).scalar_one())


def _timed_count(engine: Any, table: Any) -> tuple[int, float]:
    """``COUNT(*)`` de la tabla y los segundos que tardó (el aviso ``target_count_slow``)."""
    start = time.perf_counter()
    rows = _count(engine, table)
    return rows, time.perf_counter() - start


def count_hints(seconds: float | None) -> list[dict[str, Any]]:
    """``target_count_slow`` (``params.seconds``) si el recuento de la vista previa tardó ``SLOW_COUNT_SECONDS`` o más:
    la carga hará dos más (antes y después). Informativo, como el resto de ``performance_hints``."""
    if seconds is None or seconds < SLOW_COUNT_SECONDS:
        return []
    return [{"code": "target_count_slow", "params": {"seconds": round(seconds)}}]


def _frame_records(frame: Any, limit: int) -> list[list[str | None]]:
    rows: list[list[str | None]] = []
    for row in frame.head(limit).itertuples(index=False):
        rows.append([None if v is None or v != v else str(v)[:200] for v in row])  # NaN != NaN
    return rows


def _frames(source: Any) -> Frames:
    """``source`` como ``Frames``: un ``DataFrame`` es un solo bloque."""
    if callable(source):
        return cast(Frames, source)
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
    from util_bbdd.bulk import BulkCrud

    engine = create_sync_engine(target.db_type, target.conn_params)
    inspector = inspect(engine)
    schema = (
        resolve_schema("target", target.schema, list(inspector.get_schema_names()), inspector.dialect)
        if target.schema
        else None
    )
    crud = BulkCrud(engine, parallel=_parallel(options), execution=_execution(options))
    try:
        table = crud.reflect_table(_qualified(schema, options.table))
    except Exception:
        engine.dispose()
        raise TableNotFoundError(Msg("integrations.bulk.table_not_found", table=options.table)) from None
    pk = [c.name for c in table.primary_key.columns]
    # util_bbdd 7.1.0 (G67): mapeo, columnas obligatorias, PK e identity los resuelve ``BulkCrud.preview``; las
    # coincidencias se cuentan aparte, recorriendo el fichero entero por bloques (``_scan``).
    preview = crud.preview(frame, _qualified(schema, options.table), count_matches=False, **_preview_arguments(options))
    mapping = {"resolved": dict(preview.mapping), "ignored": list(preview.ignored_columns)}
    errors = [_issue_message(issue.code, list(issue.params.get("columns", []))) for issue in preview.issues]
    if repeated := _repeated_targets(frame, dict(preview.mapping)):
        errors.append(_issue_message("REPEATED_TARGET", repeated))
    prepared = {
        "crud": crud, "engine": engine, "table": table, "pk": pk,
        "schema": schema, "mapping": mapping, "errors": errors, "fingerprint": preview.fingerprint(),
        "update_strategy": preview.update_strategy, "text_columns": _text_columns(table, dict(preview.mapping)),
    }  # fmt: skip
    prepared["frame"] = _mapped(frame, prepared, options)
    return prepared


def _preview_arguments(options: BulkOptions) -> dict[str, Any]:
    return {
        "operation": options.operation,
        "mapping": options.mapping or None,
        "override_identity": options.override_identity,
        "exclude_autoincrement_pk": options.exclude_autoincrement_pk,
    }


def _text_columns(table: Any, resolved: dict[str, str]) -> list[str]:
    """Columnas del fichero que van a una columna de texto de la tabla."""
    from sqlalchemy import String

    texts = {column.name for column in table.columns if isinstance(column.type, String)}
    return [source for source, name in resolved.items() if name in texts]


def _number_text(value: Any) -> Any:
    """Un número como texto: sin ``.0`` ni notación científica. Lo demás (lógicos, ``NaN``, infinito, texto), igual."""
    if value is None or isinstance(value, str):
        return value
    import numpy as np

    if isinstance(value, bool | np.bool_):
        return value
    if isinstance(value, int | np.integer):
        return str(int(value))
    if isinstance(value, float | np.floating):
        return np.format_float_positional(value, trim="-") if np.isfinite(value) else value
    if isinstance(value, Decimal):
        return format(value, "f") if value.is_finite() else value
    return value


def _texts(frame: Any, prepared: dict[str, Any]) -> Any:
    """``frame`` (columnas del fichero) con los números que van a columnas de texto como texto (G104).

    ``BulkCrud`` convierte el texto hacia una columna numérica, pero no al revés: el SQL de la vista previa fallaba
    (``CompileError``) y una clave numérica no encontraba la de texto. Devuelve una copia: el bloque de un Excel se
    reutiliza en cada pasada.
    """
    import pandas as pd

    changed: dict[str, Any] = {}
    for name in prepared["text_columns"]:
        series = frame[name]
        if series.ndim > 1:  # nombre repetido en el fichero: sin cambios
            continue
        dtype = series.dtype
        if pd.api.types.is_object_dtype(dtype) or (
            pd.api.types.is_numeric_dtype(dtype) and not pd.api.types.is_bool_dtype(dtype)
        ):
            changed[name] = pd.Series([_number_text(v) for v in series], index=frame.index, dtype=object)
    return frame.assign(**changed) if changed else frame


def _mapped(frame: Any, prepared: dict[str, Any], options: BulkOptions) -> Any:
    """Bloque con las columnas de la tabla (las del mapeo resuelto; en un borrado, solo la PK)."""
    resolved, pk = prepared["mapping"]["resolved"], prepared["pk"]
    mapped = _texts(frame, prepared)[list(resolved)].rename(columns=resolved)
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


def _scan(frames: Frames, prepared: dict[str, Any], options: BulkOptions) -> Any:
    """``BulkPreview`` del fichero entero, por bloques (``preview_from_chunks``, util_bbdd 9.5.0).

    Da las filas, las coincidencias por PK en el destino, los textos que no son del tipo de su columna y los avisos. Una
    clave repetida en bloques distintos cuenta dos veces.
    """
    chunks = frames()
    try:
        return prepared["crud"].preview_from_chunks(
            (_texts(chunk, prepared) for chunk in chunks),
            _qualified(prepared["schema"], options.table),
            **_preview_arguments(options),
        )
    finally:
        _close(chunks)


def _timezone_dropped(scanned: Any) -> list[str]:
    """Columnas sin zona que recibirán fechas con ella: se guarda la hora local (``timezone_policy="naive"``)."""
    return [
        str(column)
        for warning in scanned.warnings
        if warning.code == "BULK_PREVIEW_TIMEZONE_DROPPED"
        for column in warning.params["columns"]
    ]


def structure_hash(prepared: dict[str, Any], options: BulkOptions) -> str:
    """Huella de lo que se cargará: ``BulkPreview.fingerprint()`` de util_bbdd 7.1.0 (G66): operación, tabla con su
    schema, columnas y PK de la tabla y mapeo resuelto (no los datos). ``options`` ya va en ella."""
    return str(prepared["fingerprint"])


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
        target_rows, count_seconds = _timed_count(prepared["engine"], table) if options.verify_counts else (None, None)
        scanned = _scan(frames, prepared, options)
        rows = scanned.rows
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
            "matches": scanned.matches,
            "unconvertible": [{"column": name, "rows": total} for name, total in scanned.unconvertible.items()],
            "timezone_dropped": _timezone_dropped(scanned),
            "target_rows": target_rows,
            "verify_counts": options.verify_counts,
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
            "performance_hints": (
                []
                if prepared["errors"]
                else performance_hints(prepared["engine"], options, rows, update_strategy=prepared["update_strategy"])
                + index_hints(prepared["engine"], table, options)
                + count_hints(count_seconds)
            ),
            "disable_indexes": options.disable_indexes,
        }
    finally:
        prepared["engine"].dispose()


#: ``BulkUpdateStrategy.reason`` (util_bbdd 7.2.0, G72) → aviso de la vista previa. ``row_by_row`` va por ``kind``.
_UPDATE_HINTS: Final[dict[str, str]] = {
    "BULK_UPDATE_PRIVILEGE_UNVERIFIED": "update_privilege_unverified",
    "BULK_UPDATE_OPENJSON_UNAVAILABLE": "update_openjson_unavailable",
}


def _update_hint(strategy: Any) -> dict[str, Any] | None:
    """Aviso de la estrategia del UPDATE (G72), o ``None`` si irá por conjuntos o el motor no tiene otra vía.

    - ``update_row_by_row`` (``params.privilege``): el motor admite la tabla temporal pero falta el privilegio
      (``TEMP`` en PostgreSQL, ``CREATE TEMPORARY TABLES`` en MySQL/MariaDB): de 2 a 12 veces más lento.
    - ``update_privilege_unverified`` (``params.privilege``): no se pudo comprobar sin escribir (MySQL/MariaDB con
      roles); la carga lo descubrirá y, si falta, seguirá fila a fila.
    - ``update_openjson_unavailable``: SQL Server con nivel de compatibilidad < 130, sin ``OPENJSON``: fila a fila.
    - ``executemany`` de Oracle, SQLite o HSQLDB (``BULK_UPDATE_DIALECT_WITHOUT_STAGING``): sin aviso, no hay otra vía.
    """
    if strategy is None:
        return None
    privilege = {"privilege": str(strategy.privilege)} if getattr(strategy, "privilege", None) else {}
    if strategy.kind == "row_by_row":
        return {"code": "update_row_by_row", "params": privilege}
    code = _UPDATE_HINTS.get(str(strategy.reason))
    if code is None:
        return None
    return {"code": code, "params": privilege if code == "update_privilege_unverified" else {}}


def performance_hints(
    engine: Any, options: BulkOptions, rows: int, *, update_strategy: Any = None
) -> list[dict[str, Any]]:
    """Avisos de rendimiento de la vista previa: ``{"code", "params"}``. No bloquean ni cambian lo que se carga.

    - ``sqlserver_pymssql``: INSERT en SQL Server con pymssql (el driver de la imagen por defecto). Medido: 6 veces
      más lento que pyodbc. Desde util_bbdd 7.2.0 (G76) el UPDATE va por OPENJSON (pymssql de 1 300 a 36 000 filas/s,
      a la par que pyodbc) y el DELETE ya era parecido: no avisan.
    - ``parallel_available`` (``params.workers``): sin «Paralelo», util_bbdd repartiría la carga en más de un hilo
      (``ParallelOptions(mode="auto")``, el mismo plan que daría marcarlo). No sería atómica. Si el plan falla (en el
      UPDATE de PostgreSQL consulta el privilegio ``TEMP``), no hay aviso: un aviso no hace fallar la vista previa.
    - Estrategia del UPDATE (``update_strategy``, ``BulkPreview.update_strategy``): ver :func:`_update_hint`.
    """
    from util_bbdd.bulk import AuditOptions, BulkCrud, ParallelOptions

    hints: list[dict[str, Any]] = []
    dialect = engine.dialect
    if dialect.name == "mssql" and dialect.driver == "pymssql" and options.operation == "insert":
        hints.append({"code": "sqlserver_pymssql", "params": {}})
    if options.operation == "update" and (update_hint := _update_hint(update_strategy)) is not None:
        hints.append(update_hint)
    if not options.parallel:
        crud = BulkCrud(engine, audit=AuditOptions(warn_if_disabled=False), parallel=ParallelOptions(mode="auto"))
        try:
            workers = crud.parallel_plan(options.operation, rows).workers
        except Exception as exc:  # frontera del motor: solo el tipo, el mensaje puede llevar el host
            logger.warning("Plan paralelo del aviso de rendimiento fallido", extra={"exc_type": type(exc).__name__})
            workers = 1
        if workers > 1:
            hints.append({"code": "parallel_available", "params": {"workers": workers}})
    return hints


#: Lo que hará util_bbdd con los índices en cada motor (``bulk_insert_from_chunks(disable_indexes=...)``, 7.2.0).
_INDEX_HINTS: Final[dict[str, str]] = {
    "postgresql": "indexes_postgresql",  # DROP y recreación; la tabla queda bloqueada (ACCESS EXCLUSIVE)
    "mssql": "indexes_sqlserver",  # DISABLE y REBUILD; bloqueo Sch-M
    "oracle": "indexes_oracle",  # UNUSABLE y REBUILD: DDL que confirma; UNUSABLE si el subproceso muere
}


def _secondary_indexes(table: Any) -> list[str]:
    """Índices secundarios no únicos de la tabla reflejada: los que util_bbdd desactiva (la PK y los únicos, no)."""
    return sorted(str(index.name) for index in table.indexes if not index.unique and index.name)


def index_hints(engine: Any, table: Any, options: BulkOptions) -> list[dict[str, Any]]:
    """Avisos de «Desactivar índices» (W-15.2): qué hará util_bbdd en este motor. Vacío si no se pidió.

    - ``indexes_none``: la tabla no tiene índices secundarios no únicos; la opción no cambia nada.
    - ``indexes_postgresql``/``indexes_sqlserver``/``indexes_oracle`` (``params.indexes``): cuántos y el coste propio
      del motor (bloqueo de la tabla; en Oracle, DDL que confirma).
    - ``indexes_no_effect`` (``params.engine``): MySQL/MariaDB InnoDB en la carga atómica (util_bbdd lo omite: ``DROP
      INDEX`` confirmaría la transacción) y SQLite (sin soporte).
    """
    if not options.disable_indexes:
        return []
    names = _secondary_indexes(table)
    if not names:
        return [{"code": "indexes_none", "params": {}}]
    code = _INDEX_HINTS.get(engine.dialect.name)
    if code is None:
        return [{"code": "indexes_no_effect", "params": {"engine": str(engine.dialect.name)}}]
    return [{"code": code, "params": {"indexes": len(names)}}]


def _rebuild_script(engine: Any, table: Any, outputs_dir: Path) -> None:
    """Oracle: ``ALTER INDEX … REBUILD`` de los índices que la carga marcará ``UNUSABLE``, escrito **antes** de cargar.

    util_bbdd los reconstruye al terminar, también ante un error o una cancelación; solo si el worker mata el
    subproceso (límite de tiempo) quedan ``UNUSABLE`` y este script los repara. La web no lo ejecuta (D16-8).
    """
    names = _secondary_indexes(table)
    if engine.dialect.name != "oracle" or not names:
        return
    preparer = engine.dialect.identifier_preparer
    owner = f"{preparer.quote_schema(table.schema)}." if table.schema else ""
    lines = [
        "-- Índices secundarios que la carga marca UNUSABLE (Oracle). Si la carga terminó, con o sin error, util_bbdd",
        "-- ya los reconstruyó: no hace falta ejecutar nada. Si se cortó (límite de tiempo), ejecútalo en el destino.",
        *(f"ALTER INDEX {owner}{preparer.quote(name)} REBUILD;" for name in names),
    ]
    target = outputs_dir / REBUILD_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def _index_results(crud: Any) -> list[dict[str, Any]]:
    """Resultado por índice de una carga con índices desactivados (``last_maintenance_result``); vacío si no los hubo."""
    maintenance = crud.last_maintenance_result
    return [
        {"index": r.index_name, "action": r.action, "error": _clean(r.error_msg) if r.error_msg else None}
        for r in (maintenance.index_results if maintenance is not None else [])
    ]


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
    """Carga por bloques (``bulk_*_from_chunks``): una sola transacción, sin generar SQL.

    Con ``parallel=ParallelOptions`` (util_bbdd 9.1.0, solo el insert de la web) cada bloque va en su hilo y su
    transacción; si el plan da un hilo, util_bbdd sigue en serie y atómico.
    """
    if options.operation == "insert":
        crud.bulk_insert_from_chunks(
            chunks, table, override_identity=options.override_identity,
            exclude_autoincrement_pk=options.exclude_autoincrement_pk,
            disable_indexes="secondary" if options.disable_indexes else False, **kwargs,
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
    expected_rows: int | None = None,
    progress: RunProgress | None = None,
) -> dict[str, Any]:
    """Vuelve a validar, exige la misma estructura y ejecuta la operación (``dry_run=False``).

    ``source`` es un ``DataFrame`` o ``Frames``. Carga por bloques (``bulk_*_from_chunks``) salvo con un plan paralelo
    de más de un hilo para ``expected_rows`` (las filas de la vista previa; sin ellas, las del recuento de
    update/delete), que junta los bloques en memoria. Con ``progress`` emite el avance por lote y para entre lotes si
    se cancela su token (``cancelled`` en el resultado).

    Returns:
        Resultado: filas del fichero, filas confirmadas según util_bbdd, coincidencias por PK (``None`` en insert: las
        contó la vista previa), filas del destino antes y después y su verificación (``None`` sin
        ``verify_counts``), rechazadas, plan paralelo y particiones (con errores saneados).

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
        table, engine = prepared["table"], prepared["engine"]
        # Solo update/delete: ahí las coincidencias deciden (``MatchesChangedError``, ``verify``).
        scanned = _scan(frames, prepared, options) if options.operation != "insert" else None
        matches = scanned.matches if scanned is not None else None
        if options.operation != "insert" and expected_matches is not None and matches != expected_matches:
            raise MatchesChangedError(f"{matches}")
        before = _count(engine, table) if options.verify_counts else None
        if options.disable_indexes:
            _rebuild_script(engine, table, outputs_dir)
        crud, sink = _bulk_crud(engine, options, outputs_dir)
        try:
            planned = expected_rows if expected_rows is not None else (scanned.rows if scanned is not None else None)
            rows, error, cancelled = _load(crud, frames, prepared, options, progress, planned)
        finally:
            sink.close()
        plan = crud.parallel_plan(options.operation, rows)
        # La carga ya está confirmada: si el recuento falla (p. ej. read_timeout de 30 s de MariaDB/MySQL en una
        # tabla grande), el resultado queda sin verificar (None) en lugar de dar la ejecución por fallida.
        after: int | None = None
        if options.verify_counts:
            try:
                after = _count(engine, table)
            except Exception as exc:  # frontera del motor: solo el tipo, el mensaje puede llevar el host
                logger.warning("Recuento del destino tras la carga fallido", extra={"exc_type": type(exc).__name__})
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
            if complete and before is not None and after is not None
            else None,
            "verify_counts": options.verify_counts,
            "rejected": crud.rows_rejected,
            "error": error,
            "cancelled": cancelled,
            "parallel": {"workers": plan.workers, "reasons": list(plan.reasons), "atomic": plan.atomic},
            "partitions": partitions,
            "pk_sync": pk_sync,
            "index_results": _index_results(crud) if options.disable_indexes else [],
        }
    finally:
        prepared["engine"].dispose()


def _prefetch(engine: Any, options: BulkOptions) -> bool:
    """``BatchOptions(prefetch_blocks=True)`` solo donde se midió al menos un 5 % (2026-12-11, 200 000 filas, 3
    repeticiones alternas): INSERT en SQL Server con pymssql (−8 %). MySQL, MariaDB, pyodbc y los UPDATE quedaron en el
    ruido (de −4 a +7 %).
    """
    dialect = engine.dialect
    return bool(dialect.name == "mssql" and dialect.driver == "pymssql" and options.operation == "insert")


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
        batch=BatchOptions(chunk_size=options.chunk_size, prefetch_blocks=_prefetch(engine, options)),
        audit=AuditOptions(sink=sink, warn_if_disabled=False),
        rejects=RejectOptions(
            on_error=options.on_error,
            csv_path=rejects if options.on_error == "isolate" else None,
            max_rejects=options.max_rejects if options.on_error == "isolate" else None,
        ),
        parallel=_parallel(options),
        execution=_execution(options),
    )
    return crud, sink


def _whole(crud: Any, options: BulkOptions, planned_rows: int | None) -> bool:
    """Si la carga junta el fichero en un ``DataFrame``: solo si el plan paralelo reparte en más de un hilo.

    Sin las filas (``planned_rows`` None) no se puede saber: se junta, como antes, si se pidió el plan paralelo.
    """
    if not options.parallel:
        return False
    return planned_rows is None or crud.parallel_plan(options.operation, planned_rows).workers > 1


def _load(
    crud: Any,
    frames: Any,
    prepared: dict[str, Any],
    options: BulkOptions,
    progress: RunProgress | None,
    planned_rows: int | None = None,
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
        if _whole(crud, options, planned_rows) and options.operation == "insert":
            # util_bbdd 9.1.0 (W-06): cada bloque en su hilo y su transacción, sin juntar el fichero en memoria.
            with closing(_mapped_chunks(frames, prepared, options, rows)) as chunks:
                _stream(crud, options, chunks, table_name, parallel=crud.options.parallel, **tracking)
        elif _whole(crud, options, planned_rows):
            # UPDATE/DELETE: el reparto por PK en particiones disjuntas necesita el DataFrame entero (bulk_max_rows);
            # por bloques, una clave repetida en dos bloques bloquearía dos hilos sobre la misma fila.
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
