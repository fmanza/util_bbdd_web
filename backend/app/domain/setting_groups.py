"""Grupos de ajustes administrables sencillos (ADR-018, con el mecanismo de ADR-012).

Cada ajuste del grupo parte de su variable ``UBW_*`` (el atributo homónimo de ``Settings``); un admin puede
sobrescribirlo desde la web y se guarda en ``app_settings`` con el rango que admite la web, que puede ser más estrecho
que el de la variable. Una fila fuera de rango se ignora (y se avisa). Los ajustes **efectivos** son una copia de
``Settings`` con esas filas aplicadas.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AppSetting, User

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SettingState:
    """Valor que se aplica, el de la variable ``UBW_*`` y si un admin lo cambió."""

    value: Any
    default: Any
    overridden: bool


@dataclass(frozen=True)
class SettingGroup:
    """Ajustes administrables con su rango en la web.

    Attributes:
        name: Nombre del grupo (para el log).
        adapters: Clave (atributo de ``Settings``) y validador de su rango en la web.
    """

    name: str
    adapters: Mapping[str, TypeAdapter[Any]]

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(self.adapters)

    def stored(self, db: Session) -> dict[str, Any]:
        """Valores guardados por un admin, validados uno a uno; uno fuera de rango se ignora (y se avisa)."""
        values: dict[str, Any] = {}
        for row in db.scalars(select(AppSetting).where(AppSetting.key.in_(self.keys))):
            try:
                values[row.key] = self.adapters[row.key].validate_python(row.value)
            except ValidationError:
                logger.warning(
                    "Ajuste administrable fuera de rango ignorado", extra={"group": self.name, "key": row.key}
                )
        return values

    def apply(self, db: Session, settings: Settings) -> Settings:
        """``settings`` con los valores de los admins aplicados."""
        stored = self.stored(db)
        return settings.model_copy(update=stored) if stored else settings

    def state(self, db: Session, settings: Settings) -> dict[str, SettingState]:
        """Estado de cada ajuste; ``settings`` son los de las variables (sin los cambios de los admins)."""
        stored = self.stored(db)
        return {
            key: SettingState(stored.get(key, getattr(settings, key)), getattr(settings, key), key in stored)
            for key in self.keys
        }

    def save(
        self, db: Session, admin: User, changes: Mapping[str, Any], settings: Settings
    ) -> tuple[dict[str, SettingState], dict[str, dict[str, Any]]]:
        """Guarda ``changes`` (``None`` = volver a la variable) sin confirmar la transacción.

        Returns:
            El estado tras el cambio y, por clave cambiada, ``{"from": antes, "to": después}`` (para la auditoría).
        """
        before = self.state(db, settings)
        for key, value in changes.items():
            row = db.get(AppSetting, key)
            if value is None:
                if row is not None:
                    db.delete(row)
            elif row is None:
                db.add(AppSetting(key=key, value=value, updated_by=admin.id))
            else:
                row.value, row.updated_by = value, admin.id
        db.flush()
        after = self.state(db, settings)
        diff = {
            key: {"from": before[key].value, "to": after[key].value}
            for key in changes
            if (before[key].value, before[key].overridden) != (after[key].value, after[key].overridden)
        }
        return after, diff
