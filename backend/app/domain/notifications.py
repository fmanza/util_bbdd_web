"""Notificaciones dentro de la aplicación (M5 de las mejoras opcionales; decisiones D-9 y D-10).

Al cerrar una ejecución (:func:`app.jobs.runner.finalize_run`) se avisa a quien la lanzó, en la misma transacción que
el estado final, según su preferencia ``notify_runs``: ``none``, ``long`` (las de más de un minuto y todos los fallos,
por defecto) o ``all``. Solo se avisa al que la lanzó (S-6): la notificación lleva operación, proyecto, estado,
duración y código de error, nada de parámetros ni mensajes; abrir el enlace vuelve a comprobar que sigue siendo
miembro. Una cancelación de una ejecución en cola no avisa (la hizo alguien a mano, al momento). El aviso va en un
SAVEPOINT: si falla, la ejecución se cierra igual, sin aviso, y el fallo queda en el log.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.db.models import Notification, Run, RunSchedule, User, utcnow

logger = logging.getLogger(__name__)

RUN_FINISHED: Final = "run_finished"
SCHEDULE_DISABLED: Final = "schedule_disabled"
#: Con ``long``, se avisa de las ejecuciones que duran al menos esto (D-10) y de todos los fallos.
LONG_RUN: Final = timedelta(minutes=1)
#: Las notificaciones se purgan a los 90 días, con la retención del worker.
KEEP: Final = timedelta(days=90)
MAX_PAGE: Final = 100


def _duration(run: Run) -> float | None:
    if run.started_at is None or run.finished_at is None:
        return None
    return max((run.finished_at - run.started_at).total_seconds(), 0.0)


def wants(preference: str, run: Run) -> bool:
    """La preferencia ``notify_runs`` pide avisar de ``run`` (ya en estado final)."""
    if preference == "all":
        return True
    if preference != "long":
        return False
    if run.status == "failed":
        return True
    duration = _duration(run)
    return duration is not None and duration >= LONG_RUN.total_seconds()


def notify_run_finished(db: Session, run: Run) -> Notification | None:
    """Añade (sin commit) el aviso de ``run`` para quien la lanzó, si su preferencia lo pide.

    Va en un SAVEPOINT y nunca propaga: el aviso es secundario y un fallo suyo no puede impedir cerrar la ejecución
    ni, desde ``Worker.reap``, parar el worker (F-1 de ``2026-12-22-unificacion/AUDIT_CODE.md``). El fallo se registra
    y la ejecución se cierra sin aviso. Los cambios pendientes de ``run`` se vuelcan antes, fuera del SAVEPOINT: si
    fallan ellos, el error sí se propaga, como antes de M5.
    """
    db.flush()
    try:
        with db.begin_nested():
            notification = _build(db, run)
            if notification is not None:
                db.add(notification)
    except Exception:  # el aviso nunca debe impedir cerrar la ejecución
        logger.warning("Aviso de fin de ejecución no creado", extra={"run_id": run.id}, exc_info=True)
        return None
    return notification


def _build(db: Session, run: Run) -> Notification | None:
    """El aviso de ``run`` para quien la lanzó (activo), o ``None`` si su preferencia no lo pide."""
    user = db.get(User, run.user_id) if run.user_id is not None else None
    if user is None or not user.is_active or not wants(user.notify_runs, run):
        return None
    duration = _duration(run)
    notification = Notification(
        user_id=user.id,
        kind=RUN_FINISHED,
        run_id=run.id,
        params={
            "operation": run.operation,
            "project_id": run.project_id,
            "project_name": run.project.name,
            "status": run.status,
            "error_code": run.error_code,
            "duration_seconds": round(duration) if duration is not None else None,
        },
    )
    return notification


def notify_schedule_disabled(db: Session, schedule: RunSchedule) -> None:
    """Añade (sin commit) el aviso de que ``schedule`` se desactivó sola (M3), salvo con la preferencia ``none``."""
    owner = schedule.owner
    if not owner.is_active or owner.notify_runs == "none":
        return
    project = schedule.preset.project
    db.add(
        Notification(
            user_id=owner.id,
            kind=SCHEDULE_DISABLED,
            params={
                "operation": schedule.preset.operation,
                "preset_name": schedule.preset.name,
                "project_id": project.id,
                "project_name": project.name,
            },
        )
    )


@dataclass(frozen=True)
class NotificationPage:
    items: Sequence[Notification]
    total: int
    unread: int


def unread_count(db: Session, user: User) -> int:
    query = select(func.count()).select_from(Notification)
    return db.scalar(query.where(Notification.user_id == user.id, Notification.read_at.is_(None))) or 0


def list_notifications(
    db: Session, user: User, *, unread_only: bool = False, limit: int = 20, offset: int = 0
) -> NotificationPage:
    """Las del usuario, de la más reciente a la más antigua."""
    condition = [Notification.user_id == user.id]
    if unread_only:
        condition.append(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(Notification).where(*condition)) or 0
    items = db.scalars(
        select(Notification)
        .where(*condition)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(min(limit, MAX_PAGE))
        .offset(offset)
    ).all()
    return NotificationPage(items, total, unread_count(db, user))


def mark_read(db: Session, user: User, *, ids: Sequence[int] | None = None) -> int:
    """Marca como leídas las indicadas (solo las propias; las ajenas se ignoran) o todas con ``ids=None``."""
    query = update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if ids is not None:
        query = query.where(Notification.id.in_(ids))
    result = db.execute(query.values(read_at=utcnow()))
    db.commit()
    return int(getattr(result, "rowcount", 0) or 0)


def purge_old(db: Session, *, now: datetime | None = None) -> int:
    """Borra las de más de 90 días (sin commit: la retención confirma)."""
    limit = (now or utcnow()) - KEEP
    result = db.execute(delete(Notification).where(Notification.created_at < limit))
    return int(getattr(result, "rowcount", 0) or 0)
