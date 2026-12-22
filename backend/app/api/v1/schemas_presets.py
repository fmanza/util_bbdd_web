"""Esquemas de las ejecuciones guardadas por proyecto (M2)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError

PresetName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class PresetOut(BaseModel):
    id: int
    name: str
    operation: str
    params: dict[str, Any]
    valid: bool = Field(description="Se puede lanzar: operación con formulario, parámetros válidos y alias existentes")
    invalid_reason: str | None = Field(description="Motivo, en el idioma de la petición, si no es válida")
    created_by: str | None = Field(description="Usuario que la guardó (null si ya no existe)")
    created_at: datetime
    updated_at: datetime


class PresetCreate(BaseModel):
    """Con ``operation`` y ``params``, o con ``from_run`` para copiar los de una ejecución del proyecto."""

    model_config = ConfigDict(extra="forbid")

    name: PresetName
    operation: Annotated[str, Field(min_length=1, max_length=32)] | None = None
    params: dict[str, Any] | None = None
    from_run: Annotated[str, Field(min_length=26, max_length=26)] | None = None

    @model_validator(mode="after")
    def _one_source(self) -> PresetCreate:
        if (self.from_run is None) == (self.operation is None):
            raise PydanticCustomError("api.preset_one_source", "api.preset_one_source")
        if self.from_run is not None and self.params is not None:
            raise PydanticCustomError("api.preset_params_with_run", "api.preset_params_with_run")
        return self


class PresetUpdate(BaseModel):
    """Un campo que no se envía no cambia; la operación no se cambia (se guarda otra)."""

    model_config = ConfigDict(extra="forbid")

    name: PresetName | None = None
    params: dict[str, Any] | None = None

    def changes(self) -> dict[str, Any]:
        return {key: getattr(self, key) for key in self.model_fields_set if getattr(self, key) is not None}
