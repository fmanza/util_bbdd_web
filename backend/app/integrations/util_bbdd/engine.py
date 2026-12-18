"""Engine de SQLAlchemy de util_bbdd sin la conexión directa de ``SyncDatabaseManager`` (W-08).

``SyncDatabaseManager(use_pool=False)`` abre al construirse una conexión del driver que la carga y el volcado no usan:
solo piden ``get_sqlalchemy_engine()``. ``sync_engine`` valida y normaliza los parámetros como el manager
(``ConnectionParamsManager.prepare_and_validate`` y ``DriverValidator``), crea el engine con
``SQLAlchemyEngineFactory`` (el mismo que usa el manager, con su ``SELECT 1`` de comprobación) y lo cierra con
``dispose()`` al salir.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sqlalchemy.engine import Engine


def create_sync_engine(db_type: str, conn_params: dict[str, Any]) -> Engine:
    """Engine validado como lo haría ``SyncDatabaseManager``; quien lo crea lo cierra con ``dispose()``.

    Raises:
        util_bbdd.exceptions.ValidationError: Parámetros o motor no válidos.
        util_bbdd.exceptions.DriverError: Falta el driver del motor.
        util_bbdd.exceptions.ConnectionError: No se pudo conectar.
    """
    from util_bbdd.connection import ConnectionParamsManager
    from util_bbdd.exceptions import ValidationError
    from util_bbdd.factory import DriverValidator, SQLAlchemyEngineFactory

    engine_type = db_type.lower()
    driver = DriverValidator.check_driver_availability(engine_type, conn_params)
    try:
        params = ConnectionParamsManager.prepare_and_validate(engine_type, conn_params)
    except ValueError as exc:
        raise ValidationError(str(exc), db_type=engine_type) from exc
    return SQLAlchemyEngineFactory.create_engine(
        engine_type,
        params,
        params.get("database", ""),
        sql_server_driver=driver if engine_type == "sqlserver" else "pymssql",
    )


@contextmanager
def sync_engine(db_type: str, conn_params: dict[str, Any]) -> Iterator[Engine]:
    """``create_sync_engine`` dentro de un ``with``: ``dispose()`` al salir, también si falla."""
    engine = create_sync_engine(db_type, conn_params)
    try:
        yield engine
    finally:
        engine.dispose()
