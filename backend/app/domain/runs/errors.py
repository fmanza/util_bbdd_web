"""Errores de dominio de ejecuciones y artefactos."""

from __future__ import annotations

from app.core.errors import AppError


class RunNotFoundError(AppError):
    """Ejecución inexistente o de un proyecto del que el usuario no es miembro."""

    status = 404


class ArtifactNotFoundError(AppError):
    status = 404


class UnknownOperationError(AppError):
    status = 422


class RunParamsError(AppError):
    """Parámetros de la operación no válidos (``errors`` por campo)."""

    status = 422


class RunStateError(AppError):
    """La ejecución no está en un estado que permita la acción."""

    status = 409


class QuotaExceededError(AppError):
    status = 409


class TooManyRunsError(AppError):
    status = 429


class DiffNotAvailableError(AppError):
    """La ejecución no es una comparación terminada con su diff (o se purgó)."""

    status = 404


class DiffTooLargeError(AppError):
    status = 413


class PresetNotFoundError(AppError):
    """La ejecución guardada no existe o es de otro proyecto."""

    status = 404


class PresetConflictError(AppError):
    """Ya hay una ejecución guardada con ese nombre en el proyecto."""

    status = 409


class ScheduleNotFoundError(AppError):
    """La programación no existe o es de otro proyecto."""

    status = 404


class ScheduleConflictError(AppError):
    """La ejecución guardada ya tiene una programación."""

    status = 409


class ScheduleSpecError(AppError):
    """Periodicidad o zona horaria no válidas, o programación que ya no se puede lanzar."""

    status = 422


class PresetOperationError(AppError):
    """La operación no se puede guardar ni lanzar desde una ejecución guardada (sin formulario: escrituras en destino)."""

    status = 422


class TokenOperationError(AppError):
    """La operación no se puede lanzar con un token de API (escribe en una BD destino o parte de otra ejecución)."""

    status = 403
