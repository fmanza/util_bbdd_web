"""Contexto que recibe la implementación de una operación dentro del subproceso del job."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal

from sqlalchemy import select, update

from app.core.config import Settings
from app.db.models import Run
from app.db.session import new_session
from app.domain.connections.service import ERROR_MESSAGES, prepare_connection
from app.domain.projects.service import get_project_connection
from app.i18n import Msg
from app.integrations.util_bbdd import probe

Phase = Literal["preparing", "connecting", "running", "reporting"]

#: El progreso se escribe como mucho una vez por segundo y run (SQLite tiene un único escritor), salvo cambio de fase.
PROGRESS_INTERVAL: Final = 1.0


class JobError(Exception):
    """Fallo controlado de una operación: ``code`` estable y ``message`` para el usuario (sin datos sensibles).

    ``message`` es un :class:`Msg` (ADR-015): se guarda como clave y parámetros (``runs.error_detail``) y la API lo
    compone en el idioma de quien consulta la ejecución.
    """

    def __init__(self, code: str, message: Msg) -> None:
        super().__init__(message.key)
        self.code = code
        self.message = message


@dataclass
class JobContext:
    """Datos y utilidades de un job en curso."""

    run_id: str
    project_id: int
    operation: str
    params: dict[str, Any]
    run_dir: Path
    settings: Settings
    logger: logging.Logger = field(default_factory=lambda: logging.getLogger("app.jobs.run"))
    _last_write: float = 0.0
    _last_phase: str | None = None

    def outputs(self, kind: str) -> Path:
        """Carpeta ``outputs/<kind>/`` del run."""
        path = self.run_dir / "outputs" / kind
        path.mkdir(parents=True, exist_ok=True)
        return path

    def progress(self, phase: Phase, message: str | None = None, pct: int | None = None) -> None:
        """Publica el progreso en ``runs`` (lo emite la API por SSE)."""
        now = time.monotonic()
        if phase == self._last_phase and now - self._last_write < PROGRESS_INTERVAL:
            return
        self._last_phase, self._last_write = phase, now
        with new_session() as db:
            db.execute(
                update(Run)
                .where(Run.id == self.run_id, Run.status == "running")
                .values(phase=phase, progress_message=(message or "")[:255] or None, progress_pct=pct)
            )
            db.commit()
        self.logger.info("Progreso", extra={"phase": phase, "progress": message, "pct": pct})

    def cancel_requested(self) -> bool:
        """Si un usuario pidió cancelar el run (para la parada cooperativa de util_bbdd, GAPS G1)."""
        with new_session() as db:
            return bool(db.scalar(select(Run.cancel_requested).where(Run.id == self.run_id)))

    def connection_params(self, alias: str, database: str | None = None) -> tuple[str, dict[str, Any]]:
        """``(db_type, conn_params)`` de la conexión del proyecto con ``alias``: secreto descifrado y allowlist aplicada.

        ``database``: otra base del mismo servidor, en lugar de la de la conexión.

        Raises:
            JobError: Alias desconocido o destino no utilizable (código saneado).
        """
        from app.db.models import Project

        with new_session() as db:
            project = db.get(Project, self.project_id)
            if project is None:
                raise JobError("invalid_params", Msg("jobs.project_gone"))
            try:
                link = get_project_connection(db, project, alias)
            except Exception:
                raise JobError("invalid_params", Msg("jobs.connection_alias_missing", alias=alias)) from None
            db_type = link.connection.db_type
            prepared = prepare_connection(db, link.connection, self.settings)
            db.commit()
        if prepared.conn_params is None:
            code = prepared.error_code or "unknown"
            raise JobError(code, ERROR_MESSAGES.get(code, ERROR_MESSAGES["unknown"]))
        return db_type, prepared.conn_params if database is None else {**prepared.conn_params, "database": database}

    def test_connection(self, alias: str) -> tuple[str, str | None]:
        """Prueba la conexión del proyecto con ``alias`` (allowlist incluida).

        Returns:
            ``(db_type, versión_del_servidor)``.

        Raises:
            JobError: Alias desconocido o la conexión falla (código saneado).
        """
        db_type, conn_params = self.connection_params(alias)
        result = probe.check_connection(db_type, conn_params, timeout=self.settings.connection_test_timeout)
        if not result.ok:
            code = result.error.code if result.error else "unknown"
            self.logger.info(
                "Conexión fallida",
                extra={"alias": alias, "code": code, "exc_type": result.error and result.error.exc_type},
            )
            raise JobError(code, ERROR_MESSAGES.get(code, ERROR_MESSAGES["unknown"]))
        return db_type, result.server_version
