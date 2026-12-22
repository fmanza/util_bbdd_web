"""Esquemas de las ejecuciones programadas (M3)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

ScheduleKind = Literal["daily", "weekly", "monthly"]
Time = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$", description="Hora local ``HH:MM``")]
Weekday = Annotated[int, Field(ge=0, le=6, description="Día de la semana (0 = lunes); solo con ``weekly``")]
MonthDay = Annotated[
    int, Field(ge=1, le=31, description="Día del mes; solo con ``monthly``. Un mes más corto usa su último día")
]
Timezone = Annotated[str, Field(min_length=1, max_length=64, description="Zona IANA, p. ej. ``Europe/Madrid``")]


class ScheduleSpec(BaseModel):
    """Periodicidad completa: al cambiarla se envía entera."""

    model_config = ConfigDict(extra="forbid")

    kind: ScheduleKind
    time: Time
    timezone: Timezone
    weekday: Weekday | None = None
    day: MonthDay | None = None


class ScheduleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preset_id: int
    spec: ScheduleSpec
    enabled: bool = True


class ScheduleUpdate(BaseModel):
    """Al menos un campo; quien la guarda pasa a ser en cuyo nombre se lanza."""

    model_config = ConfigDict(extra="forbid")

    spec: ScheduleSpec | None = None
    enabled: bool | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> ScheduleUpdate:
        if self.spec is None and self.enabled is None:
            raise PydanticCustomError("api.schedule_empty", "api.schedule_empty")
        return self


class ScheduleOut(BaseModel):
    id: int
    preset_id: int
    spec: ScheduleSpec
    enabled: bool
    owner: str = Field(description="Usuario en cuyo nombre se lanza: quien la guardó por última vez")
    next_run_at: datetime | None = Field(description="Próximo lanzamiento (null si está desactivada)")
    last_run_at: datetime | None = Field(description="Último lanzamiento correcto")
    last_run_id: str | None = Field(description="Ejecución del último lanzamiento (null si ya no existe)")
    last_error: str | None = Field(
        description="Por qué no se lanzó la última vez o a qué espera, en el idioma de la petición (null si se lanzó)"
    )
    consecutive_failures: int = Field(description="Lanzamientos fallidos seguidos; al tercero se desactiva")
