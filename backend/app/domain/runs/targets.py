"""Escrituras en una BD destino (ADR-008/009/010): una sola a la vez por base de datos, también
entre proyectos (migración, borrado de lo migrado, volcado, carga o restauración de constraints), y las comprobaciones
comunes al encolarlas.

La base no es siempre la de la conexión: una migración puede elegir otra del servidor (``target_database``) y, en
MariaDB y MySQL, el schema destino de un volcado o una carga **es** la base.

``migrations.check_apply``, ``dumps.check_apply``, ``dumps.check_restore`` y ``bulks.check_apply`` son secuencias de
estas funciones más las reglas propias de cada operación; el orden de las llamadas decide qué error ve el usuario.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, field_error
from app.db.models import TERMINAL_STATUSES, ProjectConnection, Run, User, utcnow
from app.domain.connections.params import resolve_paths
from app.domain.engines import get_engine
from app.domain.projects.service import Membership
from app.domain.runs.errors import RunParamsError, RunStateError
from app.i18n import Msg
from app.integrations.util_bbdd.catalog import target_fingerprint

WRITE_OPERATIONS: Final = ("migrate_apply", "migrate_undo", "dump_apply", "bulk_apply", "dump_restore")
#: Motores en los que el schema es la base de datos.
_SCHEMA_IS_DATABASE: Final = frozenset({"mariadb", "mysql"})
#: Permiso que exige cada escritura y su nombre en los mensajes.
_PERMISSION_NAMES: Final = {
    "ddl.apply": Msg("runs.permission.ddl_apply"),
    "data.write": Msg("runs.permission.data_write"),
}


@dataclass(frozen=True)
class WriteTarget:
    """Destino de una escritura: alias en su proyecto y, si no es la de la conexión, base o schema elegidos."""

    alias: str
    database: str | None = None
    schema: str | None = None

    def database_on(self, link: ProjectConnection) -> str | None:
        """Base elegida con el motor de ``link`` (``None``: la de la conexión)."""
        if self.database is None and link.connection.db_type in _SCHEMA_IS_DATABASE:
            return self.schema
        return self.database


#: Parámetro que apunta a la ejecución donde está el destino, si no está en la propia escritura.
_TARGET_IN: Final = {
    "migrate_undo": "apply_run",
    "dump_restore": "dump_run",
    "dump_apply": "preview_run",
    "bulk_apply": "preview_run",
}


def write_target(db: Session, run: Run) -> WriteTarget | None:
    """Destino de una escritura: el suyo o el de la ejecución de la que parte (``None`` si esa ya no existe)."""
    param = _TARGET_IN.get(run.operation)
    if param is not None:
        origin = db.get(Run, run.params.get(param)) if run.params.get(param) else None
        return write_target(db, origin) if origin is not None else None
    alias = run.params.get("target_connection")
    if alias is None:
        return None
    return WriteTarget(str(alias), run.params.get("target_database"), run.params.get("target_schema"))


def fingerprint(link: ProjectConnection, settings: Settings, database: str | None = None) -> str:
    """Huella de la base real de la conexión, o de ``database`` en su servidor; no necesita la contraseña."""
    connection = link.connection
    engine = get_engine(connection.db_type)
    params = resolve_paths(engine, connection.params, settings)
    return target_fingerprint(engine.db_type, params if database is None else {**params, "database": database})


def active_write(db: Session, link: ProjectConnection, settings: Settings, database: str | None = None) -> str | None:
    """Operación de escritura en cola o en curso sobre la base de ``link`` (o ``database`` en su servidor), en cualquier
    proyecto; ``None`` si no hay.

    Compara la base real, no el alias: dos proyectos, o dos conexiones de uno, pueden llegar a la misma. El mismo alias
    del proyecto con la misma base elegida cuenta siempre, por si la conexión se cambió con la escritura en curso.
    """
    runs = db.scalars(
        select(Run).where(Run.operation.in_(WRITE_OPERATIONS), Run.status.not_in((*TERMINAL_STATUSES, "purged")))
    ).all()
    wanted = fingerprint(link, settings, database)
    for run in runs:
        target = write_target(db, run)
        if target is None:
            continue
        if run.project_id == link.project_id and target.alias == link.alias and target.database_on(link) == database:
            return run.operation
        if run_fingerprint(db, run, settings) == wanted:
            return run.operation
    return None


def run_fingerprint(db: Session, run: Run, settings: Settings) -> str | None:
    """Huella de la base a la que escribe ``run``, con su conexión actual (``None`` si el proyecto ya no la tiene)."""
    target = write_target(db, run)
    if target is None:
        return None
    link = db.scalar(
        select(ProjectConnection).where(
            ProjectConnection.project_id == run.project_id, ProjectConnection.alias == target.alias
        )
    )
    return fingerprint(link, settings, target.database_on(link)) if link is not None else None


# --- comprobaciones al encolar una escritura ---------------------------------------------------------------------


def params_error(field: str, message: Msg) -> RunParamsError:
    """422 con el error en ``params.<field>``."""
    return RunParamsError(message, errors=[field_error(["body", "params", field], message)])


def check_writer(
    user: User, membership: Membership, *, permission: str, error: type[AppError], owner_only: Msg
) -> None:
    """El usuario tiene ``permission`` (``ddl.apply`` o ``data.write``) y es propietario del proyecto (403)."""
    if not user.can(permission):
        raise error(Msg("runs.missing_permission", permission=_PERMISSION_NAMES[permission]))
    if membership.role != "owner":
        raise error(owner_only)


def load_fresh_preview(
    db: Session,
    membership: Membership,
    params: dict[str, Any],
    settings: Settings,
    *,
    load: Callable[[Session, Run, Settings], dict[str, Any]],
    max_age: timedelta,
) -> tuple[Run, dict[str, Any]]:
    """Vista previa ``params["preview_run"]`` del proyecto, legible y de hace menos de ``max_age`` (422)."""
    run = db.get(Run, params["preview_run"])
    if run is None or run.project_id != membership.project.id:
        raise params_error("preview_run", Msg("runs.preview_missing"))
    try:
        preview = load(db, run, settings)
    except AppError:
        raise params_error("preview_run", Msg("runs.preview_invalid")) from None
    if run.finished_at is None or utcnow() - run.finished_at > max_age:
        raise params_error("preview_run", Msg("runs.preview_expired"))
    return run, preview


def check_target(link: ProjectConnection, engine: object, *, field: str, engine_msg: Msg) -> None:
    """La conexión destino admite escrituras y es del motor con el que se preparó la escritura (422)."""
    if link.connection.read_only:
        raise params_error(field, Msg("runs.target_read_only"))
    if link.connection.db_type != engine:
        raise params_error(field, engine_msg)


def check_confirm(params: dict[str, Any], expected: str, message: Msg | None = None) -> None:
    """``confirm`` es el texto del destino (por defecto, su alias), escrito tal cual (422)."""
    if params.get("confirm") != expected:
        raise params_error("confirm", message or Msg("runs.confirm_alias"))


def check_no_write(
    db: Session,
    link: ProjectConnection,
    settings: Settings,
    message: Msg,
    *,
    database: str | None = None,
    schema: str | None = None,
) -> None:
    """Ninguna otra escritura en cola o en curso sobre la misma base (409). ``message`` no dice de qué proyecto es.

    ``database`` y ``schema`` son los elegidos, como en :class:`WriteTarget`.
    """
    if active_write(db, link, settings, WriteTarget(link.alias, database, schema).database_on(link)):
        raise RunStateError(message)
