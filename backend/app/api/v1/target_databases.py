"""``/api/v1/projects/{id}/connections/{alias}/databases``: elegir o crear la base de datos de destino de una migración
(ADR-008)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path, status

from app.api.deps import Context, CurrentUser, DbSession, SettingsDep
from app.api.v1.schemas_migrate import DatabaseCreatedOut, DatabaseCreateIn, DatabaseOptionsOut, TargetDatabaseOut
from app.domain.projects.service import get_membership
from app.domain.runs import databases
from app.domain.runs.operations import ALIAS_PATTERN

project_router = APIRouter(prefix="/projects/{project_id}/connections/{alias}/databases", tags=["runs"])

Alias = Annotated[str, Path(pattern=ALIAS_PATTERN)]
_ERRORS: dict[int | str, dict[str, Any]] = {
    401: {"description": "No autenticado"},
    403: {"description": "Sin permiso para aplicar migraciones o conexión de solo lectura"},
    404: {"description": "El proyecto o la conexión no existen, o no eres miembro"},
    422: {"description": "En ese motor no se elige la base de datos"},
    429: {"description": "Demasiadas consultas en curso"},
    502: {"description": "No se pudo consultar el servidor (código saneado)"},
    504: {"description": "El servidor no respondió a tiempo"},
}


@project_router.get(
    "", response_model=list[TargetDatabaseOut], summary="Bases de datos del servidor destino", responses=_ERRORS
)
def list_target_databases(
    project_id: int, alias: Alias, user: CurrentUser, db: DbSession, settings: SettingsDep
) -> list[TargetDatabaseOut]:
    """Bases que ve la conexión, sin las del sistema (MariaDB, MySQL, PostgreSQL y SQL Server)."""
    rows = databases.list_databases(db, user, get_membership(db, user, project_id), alias, settings)
    return [TargetDatabaseOut.model_validate(row) for row in rows]


@project_router.get(
    "/options", response_model=DatabaseOptionsOut, summary="Con qué se puede crear una base de datos", responses=_ERRORS
)
def get_database_options(
    project_id: int, alias: Alias, user: CurrentUser, db: DbSession, settings: SettingsDep
) -> DatabaseOptionsOut:
    """Si el usuario de la conexión puede crear bases, y los charsets y collations del servidor."""
    options = databases.creation_options(db, user, get_membership(db, user, project_id), alias, settings)
    return DatabaseOptionsOut.model_validate(options)


@project_router.post(
    "", response_model=DatabaseCreatedOut, status_code=status.HTTP_201_CREATED, summary="Crear una base de datos vacía",
    responses={
        **_ERRORS,
        403: {"description": "Sin permiso en la aplicación o en el servidor, conexión de solo lectura o CSRF"},
        409: {"description": "La base de datos ya existe"},
        422: {"description": "Nombre, charset, collation o motor no válidos"},
        502: {"description": "El servidor no la creó o no se pudo llegar a él"},
        504: {"description": "El servidor no respondió a tiempo: puede haberla creado"},
    },
)  # fmt: skip
def create_target_database(
    project_id: int,
    alias: Alias,
    body: DatabaseCreateIn,
    user: CurrentUser,
    db: DbSession,
    settings: SettingsDep,
    ctx: Context,
) -> DatabaseCreatedOut:
    """Crea la base en el servidor de la conexión y queda en la auditoría. Una que ya existe no se toca."""
    created = databases.create_database(
        db,
        user,
        get_membership(db, user, project_id),
        alias,
        name=body.name,
        charset=body.charset,
        collation=body.collation,
        settings=settings,
        ctx=ctx,
    )
    return DatabaseCreatedOut.model_validate(created)
