"""Migración DDL con util_bbdd (Fase 7, ADR-008); se ejecuta dentro del subproceso del job.

- ``MigrationPlanner(source_engine, target_engine, **opciones).plan(manager_origen, schema) -> MigrationPlan``.
- El plan se guarda dos veces: ``plan.json`` (formato propio del visor, con ``statements_hash``) y
  ``migration_plan.json`` (``MigrationPlan.to_dict()``, util_bbdd 4.3.0, GAPS G26). Al aplicar, ``restore_plan``
  reconstruye el plan revisado con ``from_dict()`` y exige que ``statements_sha256()`` sea el ``statements_hash`` del
  visor: se ejecuta exactamente lo revisado sin volver a leer el origen. Los planes anteriores a la 1.3.0 (sin
  ``migration_plan.json``) ya no se aplican (2.2.0).
- Lo que toca el destino (modo seco, aplicar y borrar lo creado) está en :mod:`migrate_target`.
- Desde util_bbdd 4.3.0 la FK recibe el tipo destino de la columna referenciada (aviso ``FK_TYPE_ALIGNED``) o el plan
  queda bloqueado (``FK_TYPE_UNRESOLVED``, ``ERROR``; G28). ``fk_mismatches`` se mantiene como defensa para los planes
  guardados antes (Oracle ``INT``: PK → ``INT(11)``, FK → ``DOUBLE``) y ante regresiones: el visor avisa y, con
  destino MariaDB/MySQL (que siempre las rechaza), el modo seco falla.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Final, Literal

from app.integrations.util_bbdd.excel_reports import ReportLocale, write_plan_report
from app.integrations.util_bbdd.table_filter import build_table_filter, filter_summary

PLAN_FORMAT: Final = 1
#: Destinos que rechazan siempre una FK entre tipos distintos (InnoDB).
FK_STRICT_TARGETS: Final = frozenset({"mariadb", "mysql"})
_INT_WIDTH = re.compile(r"^(TINYINT|SMALLINT|MEDIUMINT|INT|INTEGER|BIGINT)\(\d+\)")
#: Valor de ``oracle_identity_mode`` del formulario → el que acepta ``MigrationPlanner`` (la web guarda ``identity``
#: desde la 1.x; la librería solo admite ``identity_by_default_on_null``).
ORACLE_IDENTITY_MODES: Final = {"sequence_trigger": "sequence_trigger", "identity": "identity_by_default_on_null"}
PLAN_FILE: Final = "plan.json"
#: ``MigrationPlan.to_dict()`` de util_bbdd (desde la 1.3.0); los planes anteriores no lo tienen.
UTIL_BBDD_PLAN_FILE: Final = "migration_plan.json"


class PlanChangedError(RuntimeError):
    """El plan a aplicar no emite las sentencias revisadas (el hash no coincide): el origen cambió desde el plan."""


class PlanOutdatedError(RuntimeError):
    """``migration_plan.json`` no se puede reconstruir: otra versión de util_bbdd emite otro DDL, o está dañado."""


@dataclass(frozen=True)
class PlannerOptions:
    """Opciones de ``MigrationPlanner`` que expone el formulario (las de MariaDB/MySQL solo aplican a ese destino)."""

    #: Los tres vacíos: las tablas toman los de la base de datos (util_bbdd 10.0.0; antes, ``utf8mb4`` en MariaDB/MySQL)
    charset: str | None = None
    collation: str | None = None
    pg_collation: str | None = None
    number_fallback: Literal["DOUBLE", "DECIMAL(38,10)", "DECIMAL(18,4)", "NUMERIC"] = "DOUBLE"
    #: util_bbdd 9.1.0: versión del destino, NUMERIC de PostgreSQL sin precisión y texto en destino Oracle
    target_version: str | None = None
    numeric_fallback: Literal["DECIMAL(38,10)", "NUMERIC", "DOUBLE"] = "DECIMAL(38,10)"
    oracle_length_semantics: Literal["CHAR", "BYTE"] = "CHAR"
    oracle_max_string_size: Literal["4000", "32767"] = "4000"
    storage_engine: str = "InnoDB"
    int_display_width: int = 11
    #: util_bbdd 9.3.0: tabla de MariaDB/MySQL cuya fila no cabe (``"fit"`` pasa columnas a TEXT/BLOB; ``"warn"`` avisa)
    mariadb_row_size: Literal["fit", "warn"] = "fit"
    sql_server_collation: str | None = None
    pg_schema: str | None = None
    oracle_identity_mode: Literal["sequence_trigger", "identity"] = "sequence_trigger"
    view_strategy: Literal["auto", "transpile", "passthrough"] = "auto"
    #: Filtro de tablas y vistas (util_bbdd 5.9.0): patrones separados por comas; no son argumentos del planner.
    table_include: str | None = None
    table_exclude: str | None = None
    #: Tipo destino por tipo origen (util_bbdd 6.0.0, G59); lo valida ``MigrationPlanner`` contra ``type_choices``.
    type_overrides: tuple[tuple[str, str], ...] = ()
    #: Tipo destino por columna (util_bbdd 9.1.0, TY-13 B5): ``("TABLA.COLUMNA", "TIPO")``; gana a ``type_overrides``.
    column_overrides: tuple[tuple[str, str], ...] = ()

    def kwargs(self) -> dict[str, Any]:
        """Argumentos de ``MigrationPlanner`` (sin los ``None``: util_bbdd pone sus valores por defecto)."""
        values: dict[str, Any] = {
            "charset": self.charset,
            "collation": self.collation,
            "pg_collation": self.pg_collation,
            "number_fallback": self.number_fallback,
            "engine": self.storage_engine,
            "int_display_width": self.int_display_width,
            "sql_server_collation": self.sql_server_collation,
            "pg_schema": self.pg_schema,
            "oracle_identity_mode": ORACLE_IDENTITY_MODES[self.oracle_identity_mode],
            "view_strategy": self.view_strategy,
            "type_overrides": dict(self.type_overrides) or None,
            "column_overrides": dict(self.column_overrides) or None,
            "target_version": self.target_version,
            "numeric_fallback": self.numeric_fallback,
            "oracle_length_semantics": self.oracle_length_semantics,
            "oracle_max_string_size": int(self.oracle_max_string_size),
            "mariadb_row_size": self.mariadb_row_size,
        }
        return {key: value for key, value in values.items() if value is not None}


def statements_hash(statements: list[str]) -> str:
    """SHA-256 de las sentencias del plan (separadas por un NUL, que no aparece en SQL)."""
    return hashlib.sha256("\x00".join(statements).encode("utf-8")).hexdigest()


def _warning(warning: Any) -> dict[str, Any]:
    data = asdict(warning)
    data["proposals"] = list(data.get("proposals") or ())
    return data


def _normalized_type(target_type: str) -> str:
    """Tipo comparable: sin espacios de más, en mayúsculas y sin el ancho de visualización de los enteros."""
    compact = re.sub(r"\s+", " ", target_type.strip().upper())
    return _INT_WIDTH.sub(r"\1", compact)


def fk_mismatches(tables: list[dict[str, Any]]) -> list[dict[str, str]]:
    """FK del plan cuya columna y columna referenciada tienen tipos destino distintos (GAPS G28).

    Con util_bbdd 4.3.0 debería devolver siempre una lista vacía; se mantiene como defensa (planes anteriores).
    """
    types = {
        (table["name"].lower(), col["name"].lower()): col["target_type"] for table in tables for col in table["columns"]
    }
    result: list[dict[str, str]] = []
    for table in tables:
        for fk in table["foreign_keys"]:
            for column, ref_column in zip(fk["columns"], fk.get("ref_columns") or [], strict=False):
                own = types.get((table["name"].lower(), column.lower()))
                ref = types.get((fk["ref_table"].lower(), ref_column.lower()))
                if own and ref and _normalized_type(own) != _normalized_type(ref):
                    result.append(
                        {
                            "table": table["name"],
                            "foreign_key": fk["name"],
                            "column": column,
                            "column_type": own,
                            "ref_table": fk["ref_table"],
                            "ref_column": ref_column,
                            "ref_type": ref,
                        }
                    )
    return result


def plan_to_dict(plan: Any, statements: list[str]) -> dict[str, Any]:
    """JSON del plan para el visor y para comprobarlo al aplicar (``statements_hash``)."""
    data: dict[str, Any] = {
        "format": PLAN_FORMAT,
        "source_engine": plan.source_engine,
        "target_engine": plan.target_engine,
        "source_schema": plan.source_schema,
        "error_count": plan.error_count,
        "warning_count": plan.warning_count,
        "info_count": plan.info_count,
        "statements_hash": statements_hash(statements),
        "statements": statements,
        "warnings": [_warning(w) for w in plan.warnings],
        "tables": [
            {
                "name": table.name,
                "original_name": table.original_name,
                "comment": table.comment,
                "primary_key": list(table.primary_key),
                "columns": [
                    {
                        "name": col.name,
                        "original_name": col.original_name,
                        "source_type": col.source_type,
                        "target_type": col.target_type,
                        "nullable": col.nullable,
                        "default": col.default,
                        "auto_increment": col.auto_increment,
                        "omit": col.omit,
                    }
                    for col in table.columns
                ],
                "indexes": [{"name": i.name, "columns": list(i.columns), "unique": i.unique} for i in table.indexes],
                "foreign_keys": [
                    {
                        "name": fk.name,
                        "columns": list(fk.columns),
                        "ref_table": fk.ref_table,
                        "ref_columns": list(fk.ref_columns),
                    }
                    for fk in table.foreign_keys
                ],
            }
            for table in plan.tables
        ],
        "views": [{"name": v.name, "original_name": v.original_name} for v in plan.views],
        "routines": [{"name": r.name, "routine_type": r.routine_type} for r in plan.routines],
        # util_bbdd 5.9.0: filtro con que se planificó y tablas de fuera unidas por FK (planes anteriores: sin filtro)
        "filter": filter_summary(getattr(plan, "table_filter", None)),
        "frontier": list(getattr(plan, "frontier", None) or []),
        # util_bbdd 6.0.0: tipos destino elegidos (planes anteriores: ninguno)
        "type_overrides": dict(getattr(plan, "type_overrides", None) or {}),
        # util_bbdd 9.1.0: tipos destino elegidos por columna (planes anteriores: ninguno)
        "column_overrides": dict(getattr(plan, "column_overrides", None) or {}),
    }
    data["fk_mismatches"] = fk_mismatches(data["tables"])
    data["fk_blocking"] = bool(data["fk_mismatches"]) and plan.target_engine in FK_STRICT_TARGETS
    return data


def _plan(source_engine: str, target_engine: str, manager: Any, schema: str, options: PlannerOptions) -> Any:
    from util_bbdd.migrate import MigrationPlanner

    planner = MigrationPlanner(source_engine=source_engine, target_engine=target_engine, **options.kwargs())
    return planner.plan(manager, schema, table_filter=build_table_filter(options.table_include, options.table_exclude))


def default_schema(db_type: str, conn_params: dict[str, Any], manager: Any) -> str:
    """Schema origen por defecto: el de la conexión (Oracle: el usuario; MySQL/MariaDB: la base de datos)."""
    from sqlalchemy import inspect

    if db_type == "oracle":
        return str(conn_params.get("user", "")).upper()
    if db_type in {"mysql", "mariadb"} and conn_params.get("database"):
        return str(conn_params["database"])
    return str(inspect(manager.get_sqlalchemy_engine()).default_schema_name or "")


def create_plan(
    db_type: str,
    conn_params: dict[str, Any],
    *,
    schema: str | None,
    target_engine: str,
    options: PlannerOptions,
    outputs_dir: Path,
    locale: ReportLocale = "es",
) -> dict[str, Any]:
    """Planifica y guarda ``outputs/plan/plan.json``, ``outputs/plan/migration_plan.json``, el script SQL y el Excel.

    Args:
        locale: Idioma del Excel. ``plan.json`` dice en ``excel`` si se pudo escribir.

    Returns:
        Resumen: tablas, vistas, rutinas, avisos por severidad, hash y rutas de los ficheros.
    """
    from util_bbdd import SyncDatabaseManager

    with SyncDatabaseManager(db_type, conn_params, use_pool=False) as manager:
        source_schema = schema or default_schema(db_type, conn_params, manager)
        plan = _plan(db_type, target_engine, manager, source_schema, options)
        statements = list(plan.emit_statements())
        ddl = plan.emit_ddl()
    data = plan_to_dict(plan, statements)
    data["excel"] = True
    plan_path = outputs_dir / "plan" / PLAN_FILE
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (outputs_dir / "plan" / UTIL_BBDD_PLAN_FILE).write_text(json.dumps(plan.to_dict(), ensure_ascii=False), "utf-8")
    sql_path = outputs_dir / "sql" / f"migracion_{target_engine}.sql"
    sql_path.parent.mkdir(parents=True, exist_ok=True)
    sql_path.write_text(ddl, encoding="utf-8")
    # El Excel, lo último: lo que hace falta para aplicar el plan ya está escrito.
    if not write_plan_report(plan, outputs_dir, locale):
        data["excel"] = False
        plan_path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return {
        "tables": len(data["tables"]),
        "views": len(data["views"]),
        "routines": len(data["routines"]),
        "statements": len(statements),
        "errors": data["error_count"],
        "warnings": data["warning_count"],
        "statements_hash": data["statements_hash"],
        "excel": data["excel"],
    }


def restore_plan(data: Any, expected_hash: str) -> Any:
    """``MigrationPlan`` revisado, reconstruido desde ``migration_plan.json`` (sin leer el origen).

    Raises:
        PlanOutdatedError: util_bbdd no lo acepta (otra versión emite otro DDL, o el fichero está dañado).
        PlanChangedError: No emite las sentencias del ``plan.json`` revisado.
    """
    from util_bbdd.exceptions import MigrationPlanValidationError
    from util_bbdd.migrate import MigrationPlan

    try:
        plan = MigrationPlan.from_dict(data)
    except MigrationPlanValidationError:
        raise PlanOutdatedError() from None
    current = plan.statements_sha256()
    if current != expected_hash:
        raise PlanChangedError(current)
    return plan
