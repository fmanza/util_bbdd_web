"""Límites de tiempo de las ejecuciones (ADR-017).

- **Máximo absoluto por operación**: ``UBW_JOB_TIMEOUT_OVERRIDES`` (JSON ``{"operación": segundos}``) manda; si no, el
  valor del catálogo (``OperationSpec.timeout_seconds``, p. ej. 6 h para documentar o generar grafos); si no,
  ``UBW_JOB_TIMEOUT_SECONDS``.
- **Inactividad**: las operaciones que avisan objeto a objeto (``OperationSpec.idle_timeout``) se detienen si pasan
  ``UBW_JOB_IDLE_TIMEOUT_SECONDS`` sin cambiar su progreso; ``0`` lo desactiva.
"""

from __future__ import annotations

from app.core.config import Settings
from app.domain.runs.operations import OPERATIONS


def job_timeout(operation: str, settings: Settings) -> int:
    """Segundos máximos de una ejecución de ``operation``."""
    override = settings.job_timeout_overrides.get(operation)
    if override is not None:
        return override
    spec = OPERATIONS.get(operation)
    if spec is not None and spec.timeout_seconds is not None:
        return spec.timeout_seconds
    return settings.job_timeout_seconds


def idle_timeout(operation: str, settings: Settings) -> int | None:
    """Segundos sin progreso tras los que se detiene ``operation``; ``None`` si no aplica."""
    spec = OPERATIONS.get(operation)
    if spec is None or not spec.idle_timeout or settings.job_idle_timeout_seconds <= 0:
        return None
    return settings.job_idle_timeout_seconds


def format_duration(seconds: int) -> str:
    """Duración legible e igual en los dos idiomas: ``6 h``, ``1 h 30 min``, ``45 min``, ``50 s``."""
    hours, rest = divmod(max(seconds, 0), 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours} h {minutes} min" if minutes else f"{hours} h"
    if minutes:
        return f"{minutes} min {secs} s" if secs else f"{minutes} min"
    return f"{secs} s"
