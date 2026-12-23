"""Esquemas HTTP de la migración DDL (Fase 7): plan guardado, informe del modo seco, de la aplicación y del borrado de lo
creado, y bases de datos del servidor destino."""

from __future__ import annotations

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

#: ``False`` es un aviso: la ejecución no cambia de resultado por el Excel.
EXCEL_DESCRIPTION: Final = (
    "Se generó el libro Excel; null = no lleva (también en las ejecuciones anteriores a la 3.17.0)"
)


class _Plan(BaseModel):
    # El JSON guardado puede traer campos de versiones posteriores: se ignoran.
    model_config = ConfigDict(extra="ignore")


class PlanWarningOut(_Plan):
    table: str
    column: str | None = None
    category: str
    target_type: str = ""
    message: str
    severity: Literal["INFO", "WARNING", "ERROR"]
    source_type: str | None = None
    proposals: list[str] = []
    code: str | None = None


class PlanColumnOut(_Plan):
    name: str
    original_name: str
    source_type: str
    target_type: str
    nullable: bool
    default: str | None = None
    auto_increment: bool = False
    omit: bool = False


class PlanIndexOut(_Plan):
    name: str
    columns: list[str]
    unique: bool


class PlanForeignKeyOut(_Plan):
    name: str
    columns: list[str]
    ref_table: str
    ref_columns: list[str] = []


class FkMismatchOut(_Plan):
    """FK entre columnas de tipos distintos en el destino (GAPS G28)."""

    table: str
    foreign_key: str
    column: str
    column_type: str
    ref_table: str
    ref_column: str
    ref_type: str


class PlanTableOut(_Plan):
    name: str
    original_name: str
    comment: str = ""
    primary_key: list[str] = []
    columns: list[PlanColumnOut] = []
    indexes: list[PlanIndexOut] = []
    foreign_keys: list[PlanForeignKeyOut] = []


class PlanObjectOut(_Plan):
    name: str
    original_name: str | None = None
    routine_type: str | None = None


class TableFilterOut(_Plan):
    """Patrones del filtro de tablas con que se planificó o se preparó el volcado (util_bbdd 5.9.0)."""

    include: list[str] = []
    exclude: list[str] = []


class MigrationPlanOut(_Plan):
    """Plan de migración guardado por ``migrate_plan``."""

    source_engine: str
    target_engine: str
    source_schema: str
    error_count: int
    warning_count: int
    info_count: int
    statements_hash: str
    statements: list[str]
    warnings: list[PlanWarningOut] = []
    tables: list[PlanTableOut] = []
    views: list[PlanObjectOut] = []
    routines: list[PlanObjectOut] = []
    fk_mismatches: list[FkMismatchOut] = []
    fk_blocking: bool = Field(default=False, description="El destino (MariaDB/MySQL) rechazará esas FK: no se aplica")
    filter: TableFilterOut | None = Field(default=None, description="Filtro de tablas y vistas; null = todo el schema")
    frontier: list[str] = Field(
        default=[], description="Tablas de fuera del filtro unidas por FK a las del plan (deben existir en el destino)"
    )
    type_overrides: dict[str, str] = Field(
        default={}, description="Tipo destino elegido por tipo origen (util_bbdd 6.0.0); vacío = los por defecto"
    )
    column_overrides: dict[str, str] = Field(
        default={}, description="Tipo destino elegido por columna, TABLA.COLUMNA (util_bbdd 9.1.0); vacío = ninguno"
    )
    excel: bool | None = Field(default=None, description=EXCEL_DESCRIPTION)


class ViewValidationOut(_Plan):
    view: str
    valid: bool | None = None
    method: str = ""
    error: str | None = None


class RejectedObjectOut(_Plan):
    """Sentencia del plan que el destino rechaza en el modo seco (util_bbdd 9.7.0)."""

    statement: str
    error: str


class MissingReferenceOut(_Plan):
    """Clave foránea que el destino no puede crear porque falta lo que referencia (util_bbdd 10.0.0)."""

    table: str
    constraint: str
    columns: list[str] = []
    ref_schema: str | None = Field(default=None, description="Schema de la tabla referenciada en el origen")
    ref_table: str
    ref_columns: list[str] = []
    reason: Literal["table", "column", "type", "collation"]
    detail: str = ""


TextOrigin = Literal["plan", "server", "database"]


class TextSettingsOut(_Plan):
    """Charset y collation que tendrán las tablas en el destino y de dónde salen (util_bbdd 10.0.0)."""

    charset: str | None = None
    collation: str | None = None
    charset_origin: TextOrigin
    collation_origin: TextOrigin
    exists: bool | None = Field(default=None, description="false = el servidor no los tiene o no van juntos")
    unicode: bool | None = Field(default=None, description="false = hay caracteres Unicode que no caben")
    database_charset: str | None = None
    database_collation: str | None = None


class LongKeyOut(_Plan):
    """Clave o índice que pasa del límite de InnoDB con el charset de las tablas (util_bbdd 10.0.0)."""

    table: str
    key: str
    columns: list[str] = []
    size: int
    limit: int
    effect: Literal["rejected", "truncated", "hash"]


class StatementFailureOut(_Plan):
    position: int
    statement: str
    error: str
    detail: str | None = Field(default=None, description="Causa que el servidor guarda aparte (MariaDB y MySQL)")
    caused_by: int | None = Field(default=None, description="Posición del fallo del que viene este")


class SkippedStatementOut(_Plan):
    position: int
    statement: str
    reference: MissingReferenceOut


class UndoneObjectOut(_Plan):
    kind: str
    name: str


class KeptObjectOut(_Plan):
    kind: str
    name: str
    reason: Literal[
        "has_rows", "changed", "referenced", "missing", "table_not_created", "in_use", "unsupported", "error"
    ]
    detail: str = ""


class UndoOut(_Plan):
    """Qué se borró de lo que creó una aplicación y qué se quedó, con su motivo (util_bbdd 10.0.0)."""

    dry_run: bool = Field(description="Solo se miró: no se borró nada")
    database: str | None = None
    schema_name: str | None = Field(default=None, validation_alias="schema")
    undone: list[UndoneObjectOut] = []
    kept: list[KeptObjectOut] = []
    complete: bool = Field(default=False, description="No queda nada de lo creado")
    cancelled: bool = False
    error: str | None = Field(default=None, description="Error del motor que interrumpió el borrado")


class MigrationUndoOut(UndoOut):
    """Resultado de ``migrate_undo``."""

    apply_run: str
    confirm_text: str | None = Field(default=None, description="Texto que se escribe para confirmar el borrado")
    excel: bool | None = Field(default=None, description=EXCEL_DESCRIPTION)


class MigrationReportOut(_Plan):
    """Resultado de ``migrate_apply`` (modo seco o aplicación)."""

    mode: Literal["dry_run", "apply"]
    statements_hash: str
    statements: int
    database: str | None = Field(default=None, description="Base de datos del destino, leída de él")
    schema_name: str | None = Field(default=None, validation_alias="schema")
    confirm_text: str | None = Field(default=None, description="Texto que se escribe para confirmar que se aplica aquí")
    conflicts: list[str] = []
    views: list[ViewValidationOut] = []
    objects: list[RejectedObjectOut] = Field(
        default=[], description="Modo seco: tablas, índices y claves que el destino rechaza"
    )
    partial: bool = Field(
        default=False,
        description="Modo seco: no se comprobaron todos los objetos (MySQL, MariaDB y Oracle: solo reglas conocidas)",
    )
    fk_mismatches: list[FkMismatchOut] = []
    fk_blocking: bool = False
    missing_references: list[MissingReferenceOut] = Field(
        default=[], description="Claves a tablas que faltan: se crean sin ellas con skip_missing_references"
    )
    text: TextSettingsOut | None = Field(default=None, description="Modo seco: charset y collation de las tablas")
    long_keys: list[LongKeyOut] = Field(default=[], description="Modo seco: claves más largas de lo que cabe")
    on_error: Literal["stop", "continue", "undo"] = "stop"
    applied: int = 0
    failures: list[StatementFailureOut] = Field(default=[], description="Desde la 3.15.0; antes, solo la primera")
    skipped: list[SkippedStatementOut] = Field(default=[], description="Claves no creadas (pendientes.sql)")
    undo: UndoOut | None = Field(default=None, description="Con on_error=undo y algún fallo: lo borrado")
    failed_position: int | None = None
    failed_statement: str | None = None
    error: str | None = Field(default=None, description="Mensaje del motor recortado")
    cancelled: bool = Field(default=False, description="Cancelada entre dos sentencias: las aplicadas quedan")
    excel: bool | None = Field(default=None, description=EXCEL_DESCRIPTION)


# --- bases de datos del servidor destino -------------------------------------------------------------------------

#: Nombre que admite util_bbdd al crear una base; la longitud máxima de cada motor la comprueba ella.
DATABASE_NAME_PATTERN = r"^[A-Za-z_][A-Za-z0-9_$-]*$"


class TargetDatabaseOut(BaseModel):
    name: str
    current: bool = Field(description="La de la conexión")
    can_create: bool | None = Field(description="Si se pueden crear tablas en ella; null = no se sabe")


class DatabaseCollationOut(BaseModel):
    name: str
    charset: str | None = Field(description="Charset al que pertenece; null = vale para cualquiera o no se separa")
    default: bool = Field(description="La que usa el servidor para ese charset si no se indica otra")


class DatabaseOptionsOut(BaseModel):
    """Con qué se puede crear una base de datos en el servidor."""

    can_create: bool | None = Field(description="Si el usuario de la conexión puede crear bases; null = no se sabe")
    charsets: list[str] = Field(description="Vacío en SQL Server: lo fija la collation")
    collations: list[DatabaseCollationOut]
    default_charset: str | None
    default_collation: str | None


class DatabaseCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=128, pattern=DATABASE_NAME_PATTERN)
    charset: str | None = Field(default=None, min_length=1, max_length=64, description="Vacío = el del servidor")
    collation: str | None = Field(default=None, min_length=1, max_length=128, description="Vacío = la del servidor")

    model_config = ConfigDict(extra="forbid")


class DatabaseCreatedOut(BaseModel):
    name: str
    charset: str | None = Field(description="El que ha quedado, leído del servidor; null en SQL Server")
    collation: str | None
