"""Mensajes del área ``api``: routers, dependencias de la petición y guardián de subidas (ADR-015)."""

from __future__ import annotations

from typing import Final

ES: Final[dict[str, str]] = {
    # Clases de error de app/api
    "title.not_authenticated": "No autenticado",
    "title.permission_denied": "No tienes permiso para esta acción",
    "title.invalid_csrf_token": "Token CSRF ausente o no válido",
    "title.invalid_api_token": "Token de API no válido",
    "title.api_token_not_allowed": "El token de API no permite esta acción",
    "title.ambiguous_auth": "Dos formas de autenticación a la vez",
    "title.preview_unavailable": "Este artefacto no tiene vista previa",
    "title.preview_too_large": "El artefacto es demasiado grande para la vista previa; descárgalo",
    # Guardián de subidas
    "api.upload_length_required_title": "Falta Content-Length",
    "api.upload_length_required": "La subida debe indicar su tamaño.",
    "api.upload_too_large_title": "El fichero es demasiado grande",
    "api.upload_too_large": "El máximo es {max_mb} MB.",
    "api.max_size_mb": "El máximo es {max_mb} MB.",
    # Ejecuciones
    "api.runs.not_migrate_apply": "Esta ejecución no es una aplicación de migración.",
    "api.runs.not_migrate_undo": "Esta ejecución no borra lo creado por una migración.",
    "api.runs.no_artifacts": "La ejecución no tiene artefactos.",
    "api.runs.no_artifacts_of_format": "La ejecución no tiene ese formato.",
    # Validación
    "api.preferences_empty": "Indica al menos una preferencia",
    "api.invalid_token": "No existe, ha caducado, se ha revocado o su usuario ya no puede usar tokens de API.",
    "api.token_not_allowed": "Esta ruta no admite tokens de API: inicia sesión en la aplicación.",
    "api.token_scope": "Le falta el permiso «{scope}».",
    "api.ambiguous_auth": "Envía la sesión o el token de API, no los dos.",
    "api.schedule_empty": "Indica la periodicidad o si está activada",
    "api.notifications_ids_or_all": "Indica qué notificaciones o marca todas, no las dos cosas",
    "api.preset_one_source": "Indica la operación con sus parámetros o la ejecución de la que copiarlos, no las dos cosas",
    "api.preset_params_with_run": "Al copiar una ejecución no se envían parámetros: se usan los suyos",
    "api.unknown_operations": "Operaciones desconocidas: {operations}",
    "api.memory_limit_min": "0 (sin tope) o al menos {min} MB",
}

EN: Final[dict[str, str]] = {
    "title.not_authenticated": "Not authenticated",
    "title.permission_denied": "You do not have permission for this action",
    "title.invalid_csrf_token": "CSRF token missing or invalid",
    "title.invalid_api_token": "Invalid API token",
    "title.api_token_not_allowed": "The API token does not allow this action",
    "title.ambiguous_auth": "Two authentication methods at once",
    "title.preview_unavailable": "This artefact has no preview",
    "title.preview_too_large": "The artefact is too large to preview; download it",
    "api.upload_length_required_title": "Content-Length missing",
    "api.upload_length_required": "The upload must state its size.",
    "api.upload_too_large_title": "The file is too large",
    "api.upload_too_large": "The maximum is {max_mb} MB.",
    "api.max_size_mb": "The maximum is {max_mb} MB.",
    "api.runs.not_migrate_apply": "This run is not a migration apply.",
    "api.runs.not_migrate_undo": "This run does not drop what a migration created.",
    "api.runs.no_artifacts": "The run has no artefacts.",
    "api.runs.no_artifacts_of_format": "The run has no output in that format.",
    "api.preferences_empty": "Specify at least one preference",
    "api.invalid_token": "It does not exist, has expired, was revoked, or its user can no longer use API tokens.",
    "api.token_not_allowed": "This route does not accept API tokens: sign in to the application.",
    "api.token_scope": "It lacks the “{scope}” permission.",
    "api.ambiguous_auth": "Send either the session or the API token, not both.",
    "api.schedule_empty": "Specify the frequency or whether it is enabled",
    "api.notifications_ids_or_all": "Specify which notifications or mark them all, not both",
    "api.preset_one_source": "Specify the operation with its parameters or the run to copy them from, not both",
    "api.preset_params_with_run": "When copying a run, parameters are not sent: its own are used",
    "api.unknown_operations": "Unknown operations: {operations}",
    "api.memory_limit_min": "0 (no limit) or at least {min} MB",
}
