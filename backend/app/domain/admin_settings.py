"""Ajustes efectivos de todos los grupos administrables (ADR-012, ADR-017, ADR-018).

Punto único para obtener ``Settings`` con los cambios de los admins aplicados: almacenamiento y límites de la carga
(``storage.settings``), límites de tiempo y capacidad de las ejecuciones (``runs.limit_settings``), explorador y
conexiones (``explorer.limit_settings``), política de sesión y contraseñas (``identity.policy_settings``) y límites de
peticiones (``ratelimit_settings``). Lo usan la dependencia ``SettingsDep`` de la API y el contexto de cada job.
Aplicarlo sobre unos ajustes ya efectivos da lo mismo.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domain.explorer.limit_settings import EXPLORER
from app.domain.identity.policy_settings import POLICY
from app.domain.ratelimit_settings import RATE_LIMITS
from app.domain.runs.limit_settings import effective_limits
from app.domain.storage.settings import effective_settings


def effective(db: Session, settings: Settings) -> Settings:
    """``settings`` (los de las variables ``UBW_*``) con los cambios de los admins de todos los grupos."""
    current = effective_limits(db, effective_settings(db, settings))
    for group in (EXPLORER, POLICY, RATE_LIMITS):
        current = group.apply(db, current)
    return current
