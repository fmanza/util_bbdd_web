"""``/api/v1/admin/storage``: cuota, retención, purga por cuota y límites de la carga y de las plantillas administrables
(permiso ``storage.manage``, ADR-012, ADR-018).

Los ajustes y su vista previa usan los de las variables (``RawSettingsDep``): el valor por defecto de cada uno es el de
su variable ``UBW_*``."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query, status

from app.api.deps import Context, DbSession, RawSettingsDep, SettingsDep, StorageManager
from app.api.v1.schemas_storage import PurgePreviewOut, StorageSettingsOut, StorageUpdate, UsageOut, UsagePage
from app.domain.sorting import SortOrder
from app.domain.storage import service
from app.domain.storage.service import SettingState, Usage, UsageSort

router = APIRouter(prefix="/admin/storage", tags=["admin"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "No autenticado"},
    403: {"description": "Sin el permiso o CSRF no válido"},
}


def _settings_out(state: dict[str, SettingState]) -> StorageSettingsOut:
    return StorageSettingsOut.model_validate({key: vars(value) for key, value in state.items()})


def usage_out(usage: Usage) -> UsageOut:
    return UsageOut(**vars(usage), used_bytes=usage.used_bytes, used_pct=usage.used_pct)


@router.get("", response_model=StorageSettingsOut, summary="Ajustes de almacenamiento", responses=_ERRORS)
def get_storage(_: StorageManager, db: DbSession, settings: RawSettingsDep) -> StorageSettingsOut:
    """Cada ajuste con el valor que se aplica y el de su variable ``UBW_*`` (cuota, retención, purga por cuota y
    límites de la carga de ficheros)."""
    return _settings_out(service.settings_state(db, settings))


@router.patch(
    "", response_model=StorageSettingsOut, summary="Cambiar ajustes de almacenamiento",
    responses={**_ERRORS, 422: {"description": "Valor fuera de rango"}},
)  # fmt: skip
def update_storage(
    body: StorageUpdate, admin: StorageManager, db: DbSession, settings: RawSettingsDep, ctx: Context
) -> StorageSettingsOut:
    """Un campo que no se envía no cambia; ``null`` vuelve al valor de su variable ``UBW_*``. Se aplica sin reiniciar:
    la cuota al momento y la retención en la siguiente pasada del worker (o con «Aplicar ahora»)."""
    return _settings_out(service.update_settings(db, admin, body.changes(), settings=settings, ctx=ctx))


@router.post(
    "/preview", response_model=PurgePreviewOut, summary="Qué se purgaría con esos ajustes",
    responses={**_ERRORS, 422: {"description": "Valor fuera de rango"}},
)  # fmt: skip
def preview_storage(body: StorageUpdate, _: StorageManager, db: DbSession, settings: RawSettingsDep) -> PurgePreviewOut:
    """Los ajustes actuales con los de ``body`` encima; no se borra nada."""
    return PurgePreviewOut(**vars(service.preview(db, settings, body.changes())))


@router.post(
    "/maintenance", status_code=status.HTTP_202_ACCEPTED, summary="Aplicar ahora la retención y la purga",
    responses=_ERRORS,
)  # fmt: skip
def request_maintenance(admin: StorageManager, db: DbSession, ctx: Context) -> None:
    """El worker la aplica en su siguiente ciclo (en lugar de esperar a la pasada horaria)."""
    service.request_maintenance(db, admin, ctx=ctx)


@router.get("/usage", response_model=UsagePage, summary="Espacio por usuario", responses=_ERRORS)
def storage_usage(
    _: StorageManager,
    db: DbSession,
    settings: SettingsDep,
    q: Annotated[str | None, Query(max_length=64)] = None,
    sort: UsageSort | None = None,
    order: SortOrder | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> UsagePage:
    """Espacio de ejecuciones y ficheros subidos de cada usuario frente a su cuota."""
    items, total = service.usage_page(db, settings, q=q, limit=limit, offset=offset, sort=sort, order=order)
    return UsagePage(items=[usage_out(u) for u in items], total=total)
