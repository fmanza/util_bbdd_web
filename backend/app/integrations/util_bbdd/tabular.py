"""Lectura de CSV y Excel con util_bbdd (9.5.0), sin deducir tipos: los decide la tabla destino al cargar.

pandas convertía ``01234`` en ``1234`` y ``NA`` en nulo antes de conocer la tabla. Aquí solo la celda vacía es nula; el
texto lo convierte ``BulkCrud`` según la columna. Los topes y la detección del formato son de ``domain/uploads/files.py``.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any


def read_csv(path: Path, *, delimiter: str, encoding: str, compressed: bool, nrows: int) -> Any:
    """Primeras ``nrows`` filas de un CSV, todas las columnas como texto."""
    from util_bbdd.bulk import read_tabular

    return read_tabular(
        path, delimiter=delimiter, encoding=encoding, compression="gzip" if compressed else None, nrows=nrows
    )


def iter_csv(path: Path, *, delimiter: str, encoding: str, compressed: bool, chunk_rows: int) -> Generator[Any]:
    """Un CSV por bloques; si solo tiene la cabecera, un bloque vacío con sus columnas."""
    from util_bbdd.bulk import iter_tabular

    return iter_tabular(
        path, chunk_rows=chunk_rows, delimiter=delimiter, encoding=encoding, compression="gzip" if compressed else None
    )


def read_sheet(book: Any, sheet: str, *, nrows: int) -> Any:
    """Primeras ``nrows`` filas de una hoja de un ``pandas.ExcelFile`` abierto; cada celda conserva su tipo."""
    from util_bbdd.bulk import read_tabular

    return read_tabular(book, "excel", sheet=sheet, nrows=nrows)
