"""Base de datos de destino de una migración: elegirla entre las del servidor o crear una vacía (ADR-008).

Pueden los mismos que aplican: permiso ``ddl.apply``, propietario del proyecto y conexión no ``read_only``. Las lecturas y
la creación van en un proceso aislado, con el límite de tiempo del explorador. Una base que ya existe no se toca y la web
nunca borra una.
"""

from __future__ import annotations

from typing import Any, Final

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import ProjectConnection, User
from app.domain.connections.service import probe_slot
from app.domain.explorer.metadata import connection_params, task_value
from app.domain.identity import audit
from app.domain.identity.audit import AuditAction, RequestContext
from app.domain.projects.service import Membership, get_project_connection
from app.domain.runs.migrations import MigrationForbiddenError
from app.domain.runs.targets import check_writer
from app.i18n import Msg
from app.integrations.util_bbdd import databases as engine_databases
from app.integrations.util_bbdd.databases import DATABASE_ENGINES


class DatabaseForbiddenError(AppError):
    """La conexión es de solo lectura o su usuario no puede crear bases en el servidor."""

    status = 403


class DatabaseExistsError(AppError):
    status = 409


class DatabaseRejectedError(AppError):
    """Motor, nombre, charset o collation no válidos: no se ha enviado nada al servidor."""

    status = 422


class DatabaseCreateFailedError(AppError):
    status = 502


_REJECTIONS: Final = {
    "MIGRATE_DATABASE_NAME_INVALID": "runs.database.name_invalid",
    "MIGRATE_DATABASE_CHARSET_UNKNOWN": "runs.database.charset_unknown",
    "MIGRATE_DATABASE_COLLATION_UNKNOWN": "runs.database.collation_unknown",
    "MIGRATE_DATABASE_COMBINATION_INVALID": "runs.database.combination_invalid",
}


def _target(db: Session, user: User, membership: Membership, alias: str) -> ProjectConnection:
    check_writer(
        user,
        membership,
        permission="ddl.apply",
        error=MigrationForbiddenError,
        owner_only=Msg("runs.migrate.owner_only"),
    )
    link = get_project_connection(db, membership.project, alias)
    if link.connection.read_only:
        raise DatabaseForbiddenError(Msg("runs.target_read_only"))
    if link.connection.db_type not in DATABASE_ENGINES:
        raise DatabaseRejectedError(Msg("runs.database.not_selectable"))
    return link


def list_databases(
    db: Session, user: User, membership: Membership, alias: str, settings: Settings
) -> list[dict[str, Any]]:
    """Bases del servidor que ve la conexión, sin las del sistema."""
    connection = _target(db, user, membership, alias).connection
    params = connection_params(db, connection, settings)
    with probe_slot():
        result = engine_databases.list_databases(connection.db_type, params, timeout=settings.metadata_timeout_seconds)
    return list(task_value(result))


def creation_options(db: Session, user: User, membership: Membership, alias: str, settings: Settings) -> dict[str, Any]:
    """Si se puede crear una base en el servidor y con qué charsets y collations."""
    connection = _target(db, user, membership, alias).connection
    params = connection_params(db, connection, settings)
    with probe_slot():
        result = engine_databases.creation_options(
            connection.db_type, params, timeout=settings.metadata_timeout_seconds
        )
    return dict(task_value(result))


def create_database(
    db: Session,
    user: User,
    membership: Membership,
    alias: str,
    *,
    name: str,
    charset: str | None,
    collation: str | None,
    settings: Settings,
    ctx: RequestContext,
) -> dict[str, Any]:
    """Crea una base vacía en el servidor de la conexión y lo audita, también si no se pudo.

    Raises:
        DatabaseExistsError: Ya existe (409).
        DatabaseForbiddenError: El usuario de la conexión no puede crear bases (403).
        DatabaseRejectedError: Nombre, charset, collation o combinación no válidos (422).
        DatabaseCreateFailedError: El servidor la rechazó por otra causa (502).
        DatabaseAccessError: No se pudo llegar al servidor (502) o no respondió a tiempo (504).
    """
    link = _target(db, user, membership, alias)
    params = connection_params(db, link.connection, settings)
    with probe_slot():
        result = engine_databases.create_database(
            link.connection.db_type, params, name, charset, collation, timeout=settings.metadata_timeout_seconds
        )
    created: dict[str, Any] = dict(result.value or {})
    failed = created.get("rejected") or (result.error.code if result.error is not None else None)
    audit.record(
        db, action=AuditAction.DATABASE_CREATE, ctx=ctx, actor_id=user.id,
        outcome="failure" if failed else "success", target_type="project", target_id=membership.project.id,
        details={
            "connection": alias, "name": name, "charset": created.get("charset") or charset,
            "collation": created.get("collation") or collation, **({"error": failed} if failed else {}),
        },
    )  # fmt: skip
    db.commit()
    task_value(result)
    if failed:
        raise _rejection(str(failed), name, str(created.get("reason") or ""))
    return created


def _rejection(code: str, name: str, reason: str) -> AppError:
    if code == "MIGRATE_DATABASE_EXISTS":
        return DatabaseExistsError(Msg("runs.database.exists", name=name))
    if code == "MIGRATE_DATABASE_NOT_ALLOWED":
        return DatabaseForbiddenError(Msg("runs.database.not_allowed"))
    if code in _REJECTIONS:
        return DatabaseRejectedError(Msg(_REJECTIONS[code]))
    return DatabaseCreateFailedError(Msg("runs.database.create_failed", reason=reason))
