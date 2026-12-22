"""Escrituras que aguantan dos peticiones simultáneas.

Comprobar si algo existe y guardarlo después deja un hueco: dos peticiones a la vez pasan la comprobación y la segunda
choca con el índice único. Toda alta o cambio de un valor único va dentro de :func:`unique`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import delete
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db.models import AppSetting, utcnow


@contextmanager
def unique(db: Session, column: str, error: AppError, *, clashes: Callable[[], bool] | None = None) -> Iterator[None]:
    """Guarda al salir (``flush``) y convierte el choque con el índice único de ``column`` en ``error``.

    Args:
        column: ``tabla.columna``, como la nombra SQLite. Otra restricción incumplida se propaga sin cambios.
        clashes: Comprobación que el índice no hace (p. ej. sin distinguir mayúsculas). Se repite tras guardar: la
            escritura ya tiene el bloqueo de SQLite y ve lo que otra petición acabe de confirmar.

    Raises:
        AppError: ``error``, con la transacción deshecha.
    """
    try:
        yield
        db.flush()
        if clashes is not None and clashes():
            db.rollback()
            raise error
    except IntegrityError as exc:
        db.rollback()
        reason, _, columns = str(exc.orig).partition(": ")
        if reason == "UNIQUE constraint failed" and column in columns.split(", "):
            raise error from None
        raise


def store_setting(db: Session, key: str, value: Any, *, admin_id: int) -> None:
    """Guarda un ajuste (``None`` lo quita) sin confirmar. De dos a la vez queda el último, sin error."""
    if value is None:
        db.execute(delete(AppSetting).where(AppSetting.key == key))
        return
    row = {"value": value, "updated_by": admin_id, "updated_at": utcnow()}
    upsert = insert(AppSetting).values(key=key, **row).on_conflict_do_update(index_elements=["key"], set_=row)
    db.scalars(upsert.returning(AppSetting), execution_options={"populate_existing": True}).one()
