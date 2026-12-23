"""Metadatos de util_bbdd para el explorador (Fase 4): schemas, snapshot serializado y DDL.

Las tareas (``*_task``) se ejecutan en el subproceso de :mod:`isolated`; las funciones públicas las lanzan con timeout.
El snapshot se devuelve como ``dict`` de tipos simples (a partir de los modelos neutros de ``util_bbdd.metadata``) para
cachearlo en ``config.db`` sin depender de util_bbdd fuera de esta capa.
"""

from __future__ import annotations

import dataclasses
from typing import Any, Literal

from app.integrations.util_bbdd.isolated import TaskResult, run_isolated

ObjectKind = Literal["table", "view", "routine"]

#: Schemas de sistema por motor (se marcan para ocultarlos por defecto en la UI).
SYSTEM_SCHEMAS: dict[str, frozenset[str]] = {
    "postgresql": frozenset({"information_schema", "pg_catalog", "pg_toast"}),
    "sqlserver": frozenset(
        {"sys", "INFORMATION_SCHEMA", "guest", "db_owner", "db_accessadmin", "db_securityadmin", "db_ddladmin",
         "db_backupoperator", "db_datareader", "db_datawriter", "db_denydatareader", "db_denydatawriter"}
    ),
    "mysql": frozenset({"information_schema", "mysql", "performance_schema", "sys"}),
    "mariadb": frozenset({"information_schema", "mysql", "performance_schema", "sys"}),
    "oracle": frozenset(
        {"SYS", "SYSTEM", "XDB", "OUTLN", "DBSNMP", "APPQOSSYS", "AUDSYS", "CTXSYS", "DVSYS", "GSMADMIN_INTERNAL",
         "LBACSYS", "MDSYS", "OJVMSYS", "OLAPSYS", "ORDDATA", "ORDSYS", "WMSYS", "DVF", "GGSYS", "REMOTE_SCHEDULER_AGENT",
         "SYSBACKUP", "SYSDG", "SYSKM", "SYSRAC", "SYS$UMF", "ANONYMOUS", "DIP", "GSMCATUSER", "GSMUSER", "XS$NULL",
         "ORACLE_OCM", "MDDATA", "GSMROOTUSER", "DBSFWUSER", "PDBADMIN", "VECSYS", "OPS$ORACLE", "GSMSYS"}
    ),
    "hsqldb": frozenset({"INFORMATION_SCHEMA", "SYSTEM_LOBS"}),
}  # fmt: skip


def _plain(value: Any) -> Any:
    """Modelos de util_bbdd (dataclasses congeladas) a tipos simples."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _plain(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, tuple | list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    return str(value)


def _manager(db_type: str, conn_params: dict[str, Any]) -> Any:
    from util_bbdd import SyncDatabaseManager

    return SyncDatabaseManager(db_type, conn_params, use_pool=False)


# --- tareas del subproceso ---------------------------------------------------------------------------------------


def schemas_task(db_type: str, conn_params: dict[str, Any]) -> dict[str, Any]:
    """Schemas visibles con el nombre del catálogo (``get_schema_names()``, util_bbdd 4.6.0, GAPS G17; Oracle ``BENCH``
    y no ``bench``) y el de por defecto (``metadata_source.current_schema()``). También en HSQLDB, sin SQLAlchemy."""
    with _manager(db_type, conn_params) as manager:
        names = sorted(str(n) for n in manager.get_schema_names())
        default = manager.metadata_source.current_schema()
    system = SYSTEM_SCHEMAS.get(db_type, frozenset())
    return {
        "default": str(default) if default else (names[0] if names else None),
        "schemas": [{"name": n, "system": n in system or n.upper() in system} for n in names],
    }


def snapshot_task(db_type: str, conn_params: dict[str, Any], schema: str) -> dict[str, Any]:
    """``SyncDatabaseManager.get_schema_metadata(schema)`` serializado (todas las clases de objeto)."""
    from util_bbdd.metadata import KindNotLoadedError

    with _manager(db_type, conn_params) as manager:
        snapshot = manager.get_schema_metadata(schema)

    def safe(call: Any, default: Any) -> Any:
        try:
            return call()
        except KindNotLoadedError:
            return default

    tables = safe(snapshot.tables, ())
    names = [t.name for t in tables]
    routines = safe(snapshot.routines, ())
    database = safe(snapshot.database, None)
    return {
        "engine": snapshot.engine,
        "schema": snapshot.schema,
        "database": _plain(database),
        "tables": _plain(tables),
        "views": _plain(safe(snapshot.views, ())),
        "routines": [
            {**_plain(r), "parameters": _plain(safe(lambda r=r: snapshot.routine_parameters(r.key), ()))}
            for r in routines
        ],
        "columns": {n: _plain(safe(lambda n=n: snapshot.columns(n), ())) for n in names},
        "primary_keys": {n: _plain(safe(lambda n=n: snapshot.primary_key(n), None)) for n in names},
        "uniques": {n: _plain(safe(lambda n=n: snapshot.uniques(n), ())) for n in names},
        "checks": {n: _plain(safe(lambda n=n: snapshot.checks(n), ())) for n in names},
        "indexes": {n: _plain(safe(lambda n=n: snapshot.indexes(n), ())) for n in names},
        "identity": {n: _plain(safe(lambda n=n: snapshot.identity(n), ())) for n in names},
        "foreign_keys": _plain(safe(snapshot.all_foreign_keys, ())),
    }


def ddl_task(db_type: str, conn_params: dict[str, Any], schema: str, kind: ObjectKind, name: str) -> dict[str, Any]:
    """``CREATE`` de un objeto y, en las tablas, su origen (``TableDdlMeta.origin``, util_bbdd 9.9.0)."""
    from util_bbdd.metadata import Kind
    from util_bbdd.metadata.ddl import routine_ddl, view_ddl

    with _manager(db_type, conn_params) as manager:
        if kind == "view":
            snapshot = manager.get_schema_metadata(schema, kinds={Kind.VIEWS})
            view = next((v for v in snapshot.views() if v.name == name), None)
            return {"ddl": view_ddl(view, name), "origin": None}
        if kind == "routine":
            snapshot = manager.get_schema_metadata(schema, kinds={Kind.ROUTINES})
            return {"ddl": routine_ddl(next((r for r in snapshot.routines() if r.name == name), None)), "origin": None}
        table = manager.get_table_ddl(name, schema=schema)
        return {"ddl": table.text, "origin": table.origin}


# --- API para el dominio -----------------------------------------------------------------------------------------


def list_schemas(db_type: str, conn_params: dict[str, Any], *, timeout: float) -> TaskResult:
    return run_isolated(f"{__name__}:schemas_task", {"db_type": db_type, "conn_params": conn_params}, timeout=timeout)


def read_snapshot(db_type: str, conn_params: dict[str, Any], schema: str, *, timeout: float) -> TaskResult:
    return run_isolated(
        f"{__name__}:snapshot_task", {"db_type": db_type, "conn_params": conn_params, "schema": schema}, timeout=timeout
    )


def read_ddl(
    db_type: str, conn_params: dict[str, Any], schema: str, kind: ObjectKind, name: str, *, timeout: float
) -> TaskResult:
    return run_isolated(
        f"{__name__}:ddl_task",
        {"db_type": db_type, "conn_params": conn_params, "schema": schema, "kind": kind, "name": name},
        timeout=timeout,
    )
