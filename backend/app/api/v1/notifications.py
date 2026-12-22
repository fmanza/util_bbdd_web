"""``/api/v1/auth/me/notifications``: avisos dentro de la aplicación del usuario de la sesión (M5).

Solo las propias. El recuento usa una sesión pasiva (:data:`app.api.deps.PassiveSession`): la interfaz lo consulta cada
30 s y no debe contar como actividad para el cierre por inactividad.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.api.deps import CurrentSession, DbSession, PassiveSession
from app.api.v1.schemas import NotificationCount, NotificationOut, NotificationPage, NotificationsRead
from app.domain import notifications

router = APIRouter(prefix="/auth/me/notifications", tags=["notifications"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "No autenticado"}}
_403: dict[int | str, dict[str, Any]] = {403: {"description": "Token CSRF ausente o no válido"}}


@router.get("", response_model=NotificationPage, summary="Mis notificaciones", responses=_401)
def list_notifications(
    session: CurrentSession,
    db: DbSession,
    unread: bool = False,
    limit: Annotated[int, Query(ge=1, le=notifications.MAX_PAGE)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> NotificationPage:
    """De la más reciente a la más antigua; ``unread=true``, solo las no leídas."""
    page = notifications.list_notifications(db, session.user, unread_only=unread, limit=limit, offset=offset)
    return NotificationPage(
        items=[NotificationOut.model_validate(item) for item in page.items], total=page.total, unread=page.unread
    )


@router.get("/count", response_model=NotificationCount, summary="Notificaciones sin leer", responses=_401)
def count_notifications(session: PassiveSession, db: DbSession) -> NotificationCount:
    """Cuántas quedan sin leer. No renueva la sesión (no cuenta como actividad)."""
    return NotificationCount(unread=notifications.unread_count(db, session.user))


@router.post("/read", response_model=NotificationCount, summary="Marcar como leídas", responses={**_401, **_403})
def mark_read(body: NotificationsRead, session: CurrentSession, db: DbSession) -> NotificationCount:
    """``ids`` (las ajenas se ignoran) o ``all: true``; devuelve cuántas quedan sin leer."""
    notifications.mark_read(db, session.user, ids=None if body.all else body.ids)
    return NotificationCount(unread=notifications.unread_count(db, session.user))
