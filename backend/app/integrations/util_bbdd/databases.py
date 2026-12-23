"""Bases de datos de un servidor: listarlas, ver con qué se puede crear una y crearla (util_bbdd 10.0.0).

Como en :mod:`metadata`, las tareas (``*_task``) corren en el subproceso de :mod:`isolated` y las funciones públicas las
lanzan con timeout. En Oracle no hay lista: el destino es el usuario de la conexión.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Final

from app.integrations.util_bbdd.isolated import TaskResult, run_isolated
from app.integrations.util_bbdd.sql import _engine_message

#: Motores en los que se elige y se crea la base de destino.
DATABASE_ENGINES: Final = frozenset({"mariadb", "mysql", "postgresql", "sqlserver"})


def _manager(db_type: str, conn_params: dict[str, Any]) -> Any:
    from util_bbdd import SyncDatabaseManager

    return SyncDatabaseManager(db_type, conn_params, use_pool=False)


# --- tareas del subproceso ---------------------------------------------------------------------------------------


def databases_task(db_type: str, conn_params: dict[str, Any]) -> list[dict[str, Any]]:
    """``SyncDatabaseManager.get_databases()`` sin las del sistema (salvo que sea la de la conexión)."""
    with _manager(db_type, conn_params) as manager:
        return [
            {"name": item.name, "current": item.current, "can_create": item.can_create}
            for item in manager.get_databases()
            if item.current or not item.system
        ]


def options_task(db_type: str, conn_params: dict[str, Any]) -> dict[str, Any]:
    """``database_creation_options``: permiso, charsets y collations del servidor."""
    from util_bbdd.migrate import database_creation_options

    with _manager(db_type, conn_params) as manager:
        options = database_creation_options(manager)
    return {
        "can_create": options.can_create,
        "charsets": list(options.charsets),
        "collations": [asdict(item) for item in options.collations],
        "default_charset": options.default_charset,
        "default_collation": options.default_collation,
    }


def create_task(
    db_type: str, conn_params: dict[str, Any], name: str, charset: str | None, collation: str | None
) -> dict[str, Any]:
    """``create_database``. Un rechazo no es un error de la tarea: vuelve como ``{"rejected": código, "reason": …}``."""
    from util_bbdd.exceptions import DatabaseOperationError, InvalidArgumentError
    from util_bbdd.migrate import create_database

    with _manager(db_type, conn_params) as manager:
        try:
            created = create_database(manager, name, charset=charset, collation=collation)
        except (InvalidArgumentError, DatabaseOperationError) as exc:
            code = str(getattr(exc, "code", None) or "")
            if not code.startswith("MIGRATE_DATABASE_"):
                raise
            return {"rejected": code, "reason": _engine_message(exc.__cause__ or exc)}
    return {"name": created.name, "charset": created.charset, "collation": created.collation}


# --- desde la API ------------------------------------------------------------------------------------------------


def list_databases(db_type: str, conn_params: dict[str, Any], *, timeout: float) -> TaskResult:
    return run_isolated(f"{__name__}:databases_task", {"db_type": db_type, "conn_params": conn_params}, timeout=timeout)


def creation_options(db_type: str, conn_params: dict[str, Any], *, timeout: float) -> TaskResult:
    return run_isolated(f"{__name__}:options_task", {"db_type": db_type, "conn_params": conn_params}, timeout=timeout)


def create_database(
    db_type: str, conn_params: dict[str, Any], name: str, charset: str | None, collation: str | None, *, timeout: float
) -> TaskResult:
    return run_isolated(
        f"{__name__}:create_task",
        {"db_type": db_type, "conn_params": conn_params, "name": name, "charset": charset, "collation": collation},
        timeout=timeout,
    )
