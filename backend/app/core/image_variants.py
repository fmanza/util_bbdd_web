"""Qué variantes opcionales trae la imagen en la que corre la aplicación (``docker/Dockerfile``: ``WITH_*``).

Se comprueba lo que hay, no los argumentos con que se construyó: así sirve también para una imagen propia o para una
instalación sin Docker. No conecta con nada ni importa los drivers."""

from __future__ import annotations

import configparser
import ctypes
import shutil
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path
from typing import Final, Literal

VariantName = Literal["oracle_thick", "odbc", "hsqldb"]
VariantStatus = Literal["ready", "incomplete", "absent"]
CheckName = Literal["libaio", "instant_client", "pyodbc", "odbc_driver", "java", "jaydebeapi"]

#: Drivers ODBC registrados en el sistema (unixODBC de Debian).
ODBC_INI: Final = Path("/etc/odbcinst.ini")
#: Un ``libclntsh.so`` menor es un enlace simbólico que se copió como texto (Instant Client descomprimido en Windows).
MIN_LIBRARY_BYTES: Final = 1024


@dataclass(frozen=True)
class Check:
    """Pieza que necesita una variante y si está."""

    name: CheckName
    ok: bool


@dataclass(frozen=True)
class Variant:
    """Variante de la imagen con sus piezas."""

    name: VariantName
    build_arg: str
    checks: tuple[Check, ...]

    @property
    def status(self) -> VariantStatus:
        """``ready`` con todas las piezas, ``absent`` sin ninguna e ``incomplete`` con solo algunas."""
        found = [check.ok for check in self.checks]
        if all(found):
            return "ready"
        return "incomplete" if any(found) else "absent"


def _loads(library: str) -> bool:
    try:
        ctypes.CDLL(library)
    except OSError:
        return False
    return True


def _has_instant_client(files_dir: Path, client_dir: str) -> bool:
    if not client_dir:
        return False
    try:
        return (files_dir / client_dir / "libclntsh.so").stat().st_size >= MIN_LIBRARY_BYTES
    except OSError:
        return False


def _has_sqlserver_odbc_driver(ini: Path) -> bool:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(ini, encoding="utf-8")
    except configparser.Error, OSError, UnicodeDecodeError:
        return False
    return any("SQL Server" in section for section in parser.sections())


def image_variants(files_dir: Path, oracle_client_dir: str) -> tuple[Variant, ...]:
    """Estado de cada variante en este proceso (la API y el worker usan la misma imagen)."""
    return (
        Variant(
            "oracle_thick",
            "WITH_ORACLE_THICK",
            (
                Check("libaio", _loads("libaio.so.1")),
                Check("instant_client", _has_instant_client(files_dir, oracle_client_dir)),
            ),
        ),
        Variant(
            "odbc",
            "WITH_ODBC",
            (
                Check("pyodbc", find_spec("pyodbc") is not None),
                Check("odbc_driver", _has_sqlserver_odbc_driver(ODBC_INI)),
            ),
        ),
        Variant(
            "hsqldb",
            "WITH_HSQLDB",
            (
                Check("java", shutil.which("java") is not None),
                Check("jaydebeapi", find_spec("jaydebeapi") is not None),
            ),
        ),
    )
