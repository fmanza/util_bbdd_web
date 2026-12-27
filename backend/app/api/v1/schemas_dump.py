"""Esquemas HTTP del volcado de datos (Fase 8): vista previa (modo seco) y resultado."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.schemas_migrate import EXCEL_DESCRIPTION, TableFilterOut


class _Dump(BaseModel):
    # Documentos guardados por el job: se ignoran campos de versiones posteriores.
    model_config = ConfigDict(extra="ignore")


class DumpPreviewTableOut(_Dump):
    table: str
    target_table: str | None = Field(description="Tabla del destino; null = no existe (no se cargará)")
    position: int
    in_cycle: bool
    source_rows: int
    target_rows: int | None
    source_rows_estimated: bool = Field(
        default=False, description="source_rows sale de las estadísticas del motor, no de un COUNT(*) (util_bbdd 9.1.0)"
    )
    target_rows_estimated: bool = Field(default=False, description="Ídem para target_rows")
    skipped_columns: list[str] = Field(description="Columnas del origen que el destino no tiene (no se copian)")
    missing_target_columns: list[str] = Field(
        description="Columnas del destino obligatorias que el origen no tiene (la carga de la tabla fallará)"
    )
    outside_references: list[str] = Field(description="Tablas referenciadas por FK que no entran en el volcado")


class DumpPlanWarningOut(_Dump):
    """Aviso del plan de util_bbdd (``DumpPlan.warnings``): tipos que no caben, LOB a texto, zona horaria…"""

    code: str = Field(description="Código estable (TYPE_NARROWING, TYPE_LOB_TO_VARCHAR, TYPE_TZ_LOSS…)")
    table: str | None = Field(description="Tabla de origen; null = general")
    message: str = Field(description="Explicación de util_bbdd, en el idioma de la petición")


class DumpPreviewOut(_Dump):
    """Modo seco de un volcado: orden de carga por FK, ciclos, filas y avisos por tabla."""

    source_engine: str
    target_engine: str
    source_schema: str | None
    target_schema: str | None
    truncate_target: bool
    read_consistency: Literal["off", "snapshot"] = Field(
        default="off", description="Lectura del origen en un mismo momento (util_bbdd 9.10.0)"
    )
    row_count: Literal["exact", "estimate"] = Field(default="exact", description="Recuento pedido en la vista previa")
    filter: TableFilterOut | None = Field(default=None, description="Patrones con que se eligieron las tablas")
    constraints_managed: bool = Field(description="util_bbdd desactiva y reactiva las constraints de este destino")
    tables: list[DumpPreviewTableOut]
    cycles: list[list[str]]
    load_order: list[str]
    structure_hash: str
    warnings: list[DumpPlanWarningOut] = Field(
        default_factory=list, description="Avisos del plan de util_bbdd (desde la 3.3.0; vacío en las anteriores)"
    )
    excel: bool | None = Field(default=None, description=EXCEL_DESCRIPTION)


class DumpTableResultOut(_Dump):
    table: str
    status: Literal["success", "missing_target", "skipped", "error"]
    source_rows: int
    target_rows_before: int
    target_rows_after: int
    rows_rejected: int = 0
    row_difference: int | None = Field(
        default=None,
        description="Filas de más (positivo) o de menos (negativo) respecto a lo esperado (util_bbdd 9.6.0); null = no "
        "se puede saber",
    )
    server_copy: (
        Literal[
            "applied",
            "different_engine",
            "different_server",
            "isolate",
            "value_conversion",
            "rejected_by_engine",
            "consistent_read",
        ]
        | None
    ) = Field(
        default=None,
        description="Copia en el servidor: aplicada o por qué no (util_bbdd 9.6.0); null = no se pidió o no se cargó",
    )
    skipped_columns: list[str] = []
    position: int
    in_cycle: bool = False
    error: str | None = Field(default=None, description="Primera línea del error del motor, sin datos de filas")


class DumpConstraintOut(_Dump):
    table: str
    constraint: str
    status: Literal["enabled", "failed", "unverified"]
    error: str | None = None


class DumpJournalConstraintOut(_Dump):
    table: str
    constraint: str


class DumpPendingConstraintsOut(_Dump):
    """Constraints que un volcado interrumpido dejó desactivadas en el destino (diario de util_bbdd, G31)."""

    pending: bool = Field(description="Queda el diario: hay constraints desactivadas que restaurar")
    engine: str | None = Field(default=None, description="Motor del destino según el diario")
    target_connection: str | None = Field(default=None, description="Alias de la conexión destino del volcado")
    tables: list[str] = Field(default=[], description="Tablas desactivadas enteras (SQL Server, PostgreSQL)")
    constraints: list[DumpJournalConstraintOut] = Field(default=[], description="Constraints desactivadas (Oracle)")
    created_at: str | None = Field(default=None, description="Cuándo se desactivaron (ISO 8601, UTC)")
    restore_run: str | None = Field(default=None, description="Restauración (dump_restore) en cola o en curso")


class DumpPkSyncOut(_Dump):
    table: str
    status: str
    error: str | None = None


class DumpIndexResultOut(_Dump):
    """Un índice del destino desactivado y restaurado en el volcado (``IndexActionResult`` de util_bbdd)."""

    table: str
    index: str
    action: Literal["rebuilt", "recreated", "failed", "unsupported", "skipped"] = Field(
        description="rebuilt (SQL Server, Oracle), recreated (PostgreSQL, MariaDB, MySQL), failed (ver error: el "
        "índice quedó por reconstruir), unsupported o skipped (no se desactivó; ver error)"
    )
    error: str | None = Field(default=None, description="Primera línea del error del motor, sin valores")


class DumpResultOut(_Dump):
    """Resultado de ``dump_apply``: por tabla, constraints reactivadas y contadores PK."""

    load_order: list[str]
    cycles: list[list[str]]
    report: bool = Field(description="Se generó el informe Excel")
    consistent_read: Literal["shared", "single"] | None = Field(
        default=None,
        description="El origen se leyó en un mismo momento (util_bbdd 9.10.0): por varias conexiones (shared) o por "
        "una sola (single); null = no se pidió o se canceló",
    )
    tables: list[DumpTableResultOut]
    constraints: list[DumpConstraintOut] = []
    pk_sync: list[DumpPkSyncOut] = []
    index_results: list[DumpIndexResultOut] = Field(
        default=[],
        description="Índices desactivados durante el volcado (manage_indexes); vacío si no se pidió o en resultados "
        "anteriores a la 3.19.0",
    )
    cancelled: bool = Field(
        default=False,
        description="Se canceló entre lotes: la tabla en curso se deshizo y las constraints se reactivaron; sin detalle "
        "por tabla (tables vacío)",
    )
    completed_tables: list[str] = Field(default=[], description="Tablas cargadas antes de cancelar")
