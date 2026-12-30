"""``/api/v1/admin/server-image``: variantes opcionales de la imagen del servidor (permiso ``runs.admin``)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import RawSettingsDep, RunsAdmin
from app.core.image_variants import CheckName, VariantName, VariantStatus, image_variants

router = APIRouter(prefix="/admin/server-image", tags=["admin"])

_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "No autenticado"},
    403: {"description": "Sin el permiso"},
}


class ImageCheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: CheckName
    ok: bool = Field(description="La pieza está en el servidor")


class ImageVariantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: VariantName
    build_arg: str = Field(description="Argumento de docker/Dockerfile que la incluye")
    status: VariantStatus = Field(description="ready: todas las piezas; incomplete: solo algunas; absent: ninguna")
    checks: list[ImageCheckOut]


class ServerImageOut(BaseModel):
    variants: list[ImageVariantOut]


@router.get("", response_model=ServerImageOut, summary="Variantes de la imagen del servidor", responses=_ERRORS)
def get_server_image(_: RunsAdmin, settings: RawSettingsDep) -> ServerImageOut:
    """Qué trae la imagen para Oracle en modo thick, SQL Server por ODBC y HSQLDB. Solo mira los ficheros del servidor:
    no conecta con ninguna base de datos ni devuelve rutas."""
    variants = image_variants(settings.files_dir, settings.oracle_client_dir)
    return ServerImageOut(variants=[ImageVariantOut.model_validate(variant) for variant in variants])
