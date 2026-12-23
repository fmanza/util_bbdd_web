"""Libros de Excel del plan de migración, de su destino y de la vista previa del volcado (util_bbdd 10.0.0).

Los escribe la librería (``write_plan_excel``, ``write_target_excel`` y ``write_dump_plan_excel``) a partir de sus propios
objetos; aquí solo se elige el nombre del fichero y el idioma. El libro es un extra: si no se puede escribir, la ejecución
sigue igual, no queda un fichero a medias y el informe lo dice (``excel: false``).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal

logger = logging.getLogger(__name__)

PLAN_REPORT: Final = "plan_migracion.xlsx"
TARGET_REPORT: Final = "resultado_migracion.xlsx"
DUMP_PREVIEW_REPORT: Final = "vista_previa_volcado.xlsx"

ReportLocale = Literal["es", "en"]


@dataclass
class TargetObjects:
    """Lo que devolvió util_bbdd al comprobar el destino, aplicar el plan y deshacerlo (``None``: no se llegó a hacer)."""

    check: Any | None = None
    result: Any | None = None
    undo: Any | None = None


def write_plan_report(plan: Any, outputs_dir: Path, locale: ReportLocale) -> bool:
    """Plan de migración. Va después de ``emit_ddl()``: algunos avisos solo aparecen al emitir el DDL.

    Returns:
        ``False`` si no se pudo escribir.
    """
    from util_bbdd.migrate import write_plan_excel

    return _write(outputs_dir / "excel" / PLAN_REPORT, lambda path: write_plan_excel(plan, path, locale=locale))


def write_target_report(objects: TargetObjects, outputs_dir: Path, locale: ReportLocale) -> bool | None:
    """Comprobación del destino o, si se ejecutó algo, lo aplicado y lo deshecho.

    La comprobación que precede a aplicar es parcial (la completa está en el libro del modo seco): solo sale si el plan no
    llegó a ejecutarse.

    Returns:
        ``False`` si no se pudo escribir; ``None`` si no hay nada que contar.
    """
    from util_bbdd.migrate import write_target_excel

    executed = objects.result is not None or objects.undo is not None
    check = None if executed else objects.check
    if check is None and not executed:
        return None
    return _write(
        outputs_dir / "excel" / TARGET_REPORT,
        lambda path: write_target_excel(path, check=check, result=objects.result, undo=objects.undo, locale=locale),
    )


def write_dump_preview_report(
    plan: Any,
    outputs_dir: Path,
    locale: ReportLocale,
    *,
    source_rows: Mapping[str, int],
    target_rows: Mapping[str, int],
) -> bool:
    """Vista previa del volcado, con las filas ya contadas.

    Returns:
        ``False`` si no se pudo escribir.
    """
    from util_bbdd.dump import write_dump_plan_excel

    return _write(
        outputs_dir / "excel" / DUMP_PREVIEW_REPORT,
        lambda path: write_dump_plan_excel(plan, path, locale=locale, source_rows=source_rows, target_rows=target_rows),
    )


def _write(path: Path, write: Callable[[Path], object]) -> bool:
    try:
        write(path)
    except Exception as exc:  # frontera de util_bbdd: el libro nunca hace fallar la ejecución
        logger.warning("Excel no generado", extra={"file": path.name, "exc_type": type(exc).__name__})
        with suppress(OSError):
            path.unlink(missing_ok=True)
        return False
    return True
