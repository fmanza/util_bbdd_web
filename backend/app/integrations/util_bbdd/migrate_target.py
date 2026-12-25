"""Un plan de migración en su destino: modo seco, aplicar y borrar lo creado (ADR-008); dentro del subproceso del job.

- ``MigrationPlan.execute`` aplica sentencia a sentencia con ``commit`` y **no es atómico** (G27). ``on_error`` decide qué
  pasa si una falla: ``stop`` para ahí, ``continue`` sigue con las demás y ``undo`` sigue y al final borra lo que creó esa
  ejecución (``MigrationPlan.undo``, util_bbdd 10.0.0). Si no falla ninguna, ``undo`` no borra nada.
- El modo seco comprueba el destino con ``check_target``: tablas y vistas que ya existen; tablas, índices, claves y vistas
  creados en una transacción deshecha en PostgreSQL/SQL Server; en el resto, solo reglas conocidas y sintaxis
  (comprobación parcial, GAPS G98). También dice qué claves apuntan a tablas que faltan, en qué base se ha mirado y con
  qué charset y collation quedarán las tablas (util_bbdd 10.0.0).
- Aplicar solo vale en la base del modo seco y con su mismo charset y collation (``DryRunTarget``).
- Progreso por sentencia y cancelación **solo entre sentencias** (G1). Cancelar no borra nada: lo aplicado queda y el
  informe dice qué posiciones son, para poder borrarlas después.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from contextlib import closing
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Final, Literal

from app.integrations.util_bbdd.dump import redact_values
from app.integrations.util_bbdd.excel_reports import TargetObjects
from app.integrations.util_bbdd.migrate import plan_to_dict
from app.integrations.util_bbdd.sql import _engine_message

AUDIT_FILE: Final = "migracion.jsonl"
#: Script con las claves que no se crearon porque falta lo que referencian.
PENDING_FILE: Final = "pendientes.sql"
#: Lo que se guarda de cada sentencia en el informe (la completa está en el plan).
MAX_STATEMENT: Final = 4000

OnError = Literal["stop", "continue", "undo"]
Target = tuple[str, dict[str, Any]]


class PlanBlockedError(ValueError):
    """El plan tiene avisos de severidad ``ERROR``: util_bbdd no lo ejecuta."""


class FkTypeMismatchError(RuntimeError):
    """FK entre columnas de tipos distintos en un destino que las rechaza (MariaDB/MySQL)."""


class TargetConflictError(RuntimeError):
    """El destino ya tiene tablas que el plan crearía."""

    def __init__(self, tables: list[str], raw: TargetObjects | None = None) -> None:
        super().__init__(", ".join(tables))
        self.tables = tables
        self.raw = raw or TargetObjects()


class TargetChangedError(RuntimeError):
    """El destino no es el que se comprobó: otra base o schema (``database``) u otro charset o collation (``text``)."""

    def __init__(self, what: Literal["database", "text"]) -> None:
        super().__init__(what)
        self.what = what


@dataclass(frozen=True)
class DryRunTarget:
    """Dónde se hizo la comprobación previa y con qué charset y collation estaba la base (``None``: no se sabe)."""

    database: str | None = None
    schema: str | None = None
    charset: str | None = None
    collation: str | None = None

    @classmethod
    def from_report(cls, report: dict[str, Any]) -> DryRunTarget:
        text = report.get("text") or {}
        return cls(
            report.get("database"), report.get("schema"), text.get("database_charset"), text.get("database_collation")
        )


@dataclass
class ApplyReport:
    """Resultado del modo seco o de la aplicación (``report.json`` del run)."""

    mode: Literal["dry_run", "apply"]
    statements_hash: str
    statements: int
    #: Base y schema del destino, leídos de él (en Oracle, sin base).
    database: str | None = None
    schema: str | None = None
    conflicts: list[str] = field(default_factory=list)
    views: list[dict[str, Any]] = field(default_factory=list)
    #: Tablas, índices y claves que el destino rechaza, y si no se pudieron comprobar todos (util_bbdd 9.7.0).
    objects: list[dict[str, str]] = field(default_factory=list)
    partial: bool = False
    fk_mismatches: list[dict[str, str]] = field(default_factory=list)
    fk_blocking: bool = False
    #: util_bbdd 10.0.0: claves a tablas que faltan, charset y collation que tendrán las tablas y claves largas.
    missing_references: list[dict[str, Any]] = field(default_factory=list)
    text: dict[str, Any] | None = None
    long_keys: list[dict[str, Any]] = field(default_factory=list)
    on_error: OnError = "stop"
    applied: int = 0
    #: Posiciones (desde 1) de las sentencias aplicadas: lo que se puede borrar después.
    applied_positions: list[int] = field(default_factory=list)
    failures: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    #: La primera que falló (los mismos campos que antes de la 3.15.0).
    failed_position: int | None = None
    failed_statement: str | None = None
    error: str | None = None
    #: Se canceló entre dos sentencias: ``applied`` quedaron aplicadas.
    cancelled: bool = False
    #: Con ``on_error="undo"`` y algún fallo: lo que se borró y lo que se conservó.
    undo: dict[str, Any] | None = None
    #: Si se pudo escribir el Excel; ``None``: no hay.
    excel: bool | None = None

    def __post_init__(self) -> None:
        #: Lo que devolvió util_bbdd, para el Excel; no es un campo: no va a ``report.json``.
        self.raw = TargetObjects()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class UndoReport:
    """Resultado de borrar lo que creó una aplicación, o de mirar qué se borraría (``dry_run``)."""

    dry_run: bool
    database: str | None = None
    schema: str | None = None
    undone: list[dict[str, str]] = field(default_factory=list)
    kept: list[dict[str, str]] = field(default_factory=list)
    #: No queda nada de lo creado (con ``dry_run``, no quedaría).
    complete: bool = False
    cancelled: bool = False
    #: El borrado se interrumpió por un error del motor.
    error: str | None = None
    #: Como en :class:`ApplyReport`.
    excel: bool | None = None

    def __post_init__(self) -> None:
        self.raw = TargetObjects()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# --- lectura del destino -----------------------------------------------------------------------------------------


def _message(text: str | None) -> str | None:
    """Primera línea de un texto del motor, sin URL ni parámetros y recortada."""
    return redact_values(_engine_message(RuntimeError(text))) if text and text.strip() else None


def _sql(statement: str) -> str:
    """La sentencia sin los comentarios que la preceden, recortada."""
    lines = statement.strip().splitlines()
    while lines and (not lines[0].strip() or lines[0].strip().startswith("--")):
        lines.pop(0)
    return "\n".join(lines)[:MAX_STATEMENT]


def _current_database(manager: Any) -> str | None:
    return next((item.name for item in manager.get_databases() if item.current), None)


def _check_expected(manager: Any, schema: str, expected: DryRunTarget) -> str | None:
    """Base actual de la conexión, si es la comprobada y sigue con su charset y su collation.

    Raises:
        TargetChangedError: No lo es.
    """
    from util_bbdd.metadata import Kind

    database = _current_database(manager)
    if (expected.database and database and expected.database != database) or (
        expected.schema and expected.schema != schema
    ):
        raise TargetChangedError("database")
    if expected.charset or expected.collation:
        manager.metadata_source.invalidate(schema, kinds=(Kind.DATABASE,))
        meta = manager.metadata_source.snapshot(schema, kinds=(Kind.DATABASE,)).database()
        if meta is not None and (
            (expected.charset and expected.charset != meta.charset)
            or (expected.collation and expected.collation != meta.collation)
        ):
            raise TargetChangedError("text")
    return database


def _reference(reference: Any) -> dict[str, Any]:
    data = asdict(reference)
    data["columns"], data["ref_columns"] = list(reference.columns), list(reference.ref_columns)
    return data


def _check_target(report: ApplyReport, plan: Any, manager: Any) -> None:
    """Anota en ``report`` las tablas y vistas del plan que ya existen y, en modo seco, lo que el destino rechaza.

    ``check_target`` busca en el ``pg_schema`` del plan con destino PostgreSQL (el script emite ``SET search_path``) y,
    en el resto, en el schema por defecto de la conexión.
    """
    dry_run = report.mode == "dry_run"
    check = plan.check_target(manager, validate_views=dry_run and bool(plan.views), validate_objects=dry_run)
    report.raw.check = check
    report.schema = check.schema
    report.conflicts = sorted({conflict.name for conflict in check.conflicts})
    report.views = [
        {"view": r.view, "valid": r.valid, "method": r.method, "error": _message(r.error)} for r in check.views
    ]
    report.objects = [{"statement": f.statement, "error": _message(f.error) or ""} for f in check.objects]
    report.partial = check.partial
    report.missing_references = [_reference(reference) for reference in check.missing_references]
    if dry_run:
        report.database = check.database
        report.text = asdict(check.text) if check.text is not None else None
        report.long_keys = [{**asdict(key), "columns": list(key.columns)} for key in check.long_keys]


# --- aplicar -----------------------------------------------------------------------------------------------------


def apply_plan(
    plan: Any,
    target: Target,
    *,
    mode: Literal["dry_run", "apply"],
    outputs_dir: Path,
    progress: Any | None = None,
    on_error: OnError = "stop",
    skip_missing_references: bool = False,
    expected: DryRunTarget | None = None,
) -> ApplyReport:
    """Según ``mode``, comprueba el destino sin cambios (modo seco) o aplica el plan ya verificado.

    Args:
        plan: El de ``restore_plan`` (hash ya comprobado).
        target: ``(db_type, conn_params)`` del destino, con la base elegida.
        progress: ``RunProgress``, solo al aplicar: un evento por sentencia. Si se cancela su token, la aplicación para
            antes de la siguiente sentencia y el informe vuelve con ``cancelled`` y las aplicadas.
        on_error: Qué hacer si falla una sentencia (cabecera del módulo).
        skip_missing_references: No crear las claves a tablas que faltan; quedan en ``outputs/sql/pendientes.sql``.
        expected: Destino del modo seco; aplicar exige que siga siendo ese.

    Raises:
        PlanBlockedError: El plan tiene avisos ``ERROR``.
        TargetChangedError: Solo en ``apply``: el destino no es el del modo seco.
        TargetConflictError: Solo en ``apply``: el destino ya tiene tablas o vistas del plan (en ``dry_run`` se
            informan).
        FkTypeMismatchError: Solo en ``apply`` con destino MariaDB/MySQL (en ``dry_run`` se informa).
    """
    from util_bbdd import SyncDatabaseManager

    if plan.error_count:
        raise PlanBlockedError(str(plan.error_count))
    checked = plan_to_dict(plan, list(plan.emit_statements()))
    report = ApplyReport(
        mode=mode,
        statements_hash=checked["statements_hash"],
        statements=plan.execute(None, dry_run=True).total,  # las que se envían (sin las de solo comentarios)
        fk_mismatches=checked["fk_mismatches"],
        fk_blocking=checked["fk_blocking"],
        on_error=on_error,
    )
    if mode == "apply" and report.fk_blocking:
        raise FkTypeMismatchError(str(len(report.fk_mismatches)))
    target_type, target_params = target
    with SyncDatabaseManager(target_type, target_params, use_pool=False) as manager:
        _check_target(report, plan, manager)
        if mode == "dry_run":
            return report
        report.database = _check_expected(manager, str(report.schema), expected or DryRunTarget())
        if report.conflicts:
            raise TargetConflictError(report.conflicts, report.raw)
        _execute(report, plan, manager, outputs_dir, progress, skip_missing_references)
        if on_error == "undo" and report.failures and progress is not None and progress.token.is_cancelled():
            report.cancelled = True  # se pidió con la última sentencia: cancelar no borra nada
        if on_error == "undo" and report.failures and not report.cancelled:
            undone = _undo(plan, manager, report.applied_positions, outputs_dir, progress, dry_run=False)
            undone.database, undone.schema = report.database, report.schema
            report.undo = undone.to_dict()
            report.raw.undo = undone.raw.undo
            report.cancelled = undone.cancelled
    return report


def _execute(
    report: ApplyReport, plan: Any, manager: Any, outputs_dir: Path, progress: Any | None, skip_missing: bool
) -> None:
    from util_bbdd.audit import JsonLinesAuditSink
    from util_bbdd.exceptions import MigrationStatementError, OperationCancelledError

    with closing(JsonLinesAuditSink(outputs_dir / "audit" / AUDIT_FILE)) as sink:
        try:
            result = plan.execute(
                manager,
                audit_sink=sink,
                stop_on_error=report.on_error == "stop",
                skip_missing_references=skip_missing,
                on_progress=progress,
                cancel_token=progress.token if progress is not None else None,
            )
        except MigrationStatementError as exc:
            result = exc.result
        except OperationCancelledError as exc:
            report.cancelled = True
            result = exc.result
    if result is not None:
        _record_result(report, result, outputs_dir)


def _record_result(report: ApplyReport, result: Any, outputs_dir: Path) -> None:
    """Aplicadas, fallidas y omitidas de ``ExecutionResult``, y el script de las omitidas."""
    report.raw.result = result
    report.applied = result.applied
    report.applied_positions = list(result.applied_positions)
    report.failures = [
        {
            "position": failure.position,
            "statement": _sql(failure.statement),
            "error": _message(failure.message) or failure.error_type,
            "detail": _message(failure.detail),
            "caused_by": failure.caused_by,
        }
        for failure in result.failures
    ]
    report.skipped = [
        {"position": item.position, "statement": _sql(item.statement), "reference": _reference(item.reference)}
        for item in result.skipped
    ]
    if report.failures:
        first = report.failures[0]
        report.failed_position = first["position"]
        report.failed_statement = str(first["statement"]).split("\n", 1)[0][:200] or None
        report.error = first["error"]
    if result.pending_sql:
        path = outputs_dir / "sql" / PENDING_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.pending_sql, encoding="utf-8")


# --- borrar lo creado --------------------------------------------------------------------------------------------


def undo_plan(
    plan: Any,
    target: Target,
    positions: Iterable[int],
    *,
    dry_run: bool,
    outputs_dir: Path,
    progress: Any | None = None,
    expected: DryRunTarget | None = None,
) -> UndoReport:
    """Borra del destino lo que creó una aplicación de ``plan``, o dice qué se borraría.

    Solo borra lo que está en ``positions``; se queda, con su motivo, una tabla con filas, cambiada o usada por otra
    que se queda (``MigrationPlan.undo``, util_bbdd 10.0.0). Nunca borra la base.

    Raises:
        TargetChangedError: El destino no es ``expected``.
    """
    from util_bbdd import SyncDatabaseManager

    target_type, target_params = target
    with SyncDatabaseManager(target_type, target_params, use_pool=False) as manager:
        schema = str(plan.check_target(manager).schema)
        database = _check_expected(manager, schema, expected or DryRunTarget())
        report = _undo(plan, manager, positions, outputs_dir, progress, dry_run=dry_run)
        report.database, report.schema = database, schema
        return report


def _undo(
    plan: Any, manager: Any, positions: Iterable[int], outputs_dir: Path, progress: Any | None, *, dry_run: bool
) -> UndoReport:
    from util_bbdd.audit import JsonLinesAuditSink
    from util_bbdd.exceptions import OperationCancelledError

    report = UndoReport(dry_run=dry_run)
    with closing(JsonLinesAuditSink(outputs_dir / "audit" / AUDIT_FILE)) as sink:
        try:
            result = plan.undo(
                manager,
                positions,
                dry_run=dry_run,
                audit_sink=sink,
                on_progress=progress,
                cancel_token=progress.token if progress is not None else None,
            )
        except OperationCancelledError as exc:
            report.cancelled = True
            result = exc.result
        except Exception as exc:  # frontera de util_bbdd: el informe de lo aplicado no se puede perder
            report.error = redact_values(_engine_message(exc.__cause__ or exc))
            return report
    if result is not None:
        report.raw.undo = result
        report.undone = [{"kind": item.kind, "name": item.name} for item in result.undone]
        report.kept = [
            {"kind": k.kind, "name": k.name, "reason": k.reason, "detail": _message(k.detail) or ""}
            for k in result.kept
        ]
        report.complete = bool(result.complete) and not report.cancelled
    return report


def applied_positions(report: dict[str, Any] | None, audit_file: Path | None) -> list[int]:
    """Sentencias que aplicó una ejecución ``migrate_apply``: lo que se puede borrar.

    Args:
        report: Su ``report.json``. Los anteriores a la 3.15.0 solo dicen cuántas: como paraban en el primer fallo, son
            las primeras. ``None`` si el job murió antes de escribirlo.
        audit_file: Su ``migracion.jsonl``, que se escribe sentencia a sentencia: vale cuando no hay informe.
    """
    if report is not None:
        positions = report.get("applied_positions")
        if positions is not None:
            return [int(p) for p in positions]
        return list(range(1, int(report.get("applied") or 0) + 1))
    if audit_file is None or not audit_file.is_file():
        return []
    found: set[int] = set()
    for line in audit_file.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except ValueError:  # la última línea puede estar a medias
            continue
        position = (event.get("attributes") or {}).get("position") if isinstance(event, dict) else None
        if isinstance(position, int) and event.get("kind") == "statement" and event.get("status") == "ok":
            found.add(position)
    return sorted(found)
