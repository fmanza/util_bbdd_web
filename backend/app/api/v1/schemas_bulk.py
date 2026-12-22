"""Esquemas HTTP de la carga bulk (Fase 9): vista previa (modo seco) y resultado."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Bulk(BaseModel):
    # Documentos guardados por el job: se ignoran campos de versiones posteriores.
    model_config = ConfigDict(extra="ignore")


class BulkPlanOut(_Bulk):
    workers: int
    reasons: list[str] = []
    atomic: bool | None = Field(
        default=None,
        description="La carga irá en una sola transacción (ParallelPlan.atomic); null en documentos anteriores a la 1.5.0",
    )


class BulkHintOut(_Bulk):
    """Aviso de rendimiento de la vista previa: informativo, no bloquea ni cambia lo que se carga."""

    code: str = Field(
        description="sqlserver_pymssql (INSERT en SQL Server con pymssql: mucho más lento que pyodbc), "
        "parallel_available (sin «Paralelo», util_bbdd repartiría la carga en params.workers hilos, no atómica), "
        "update_row_by_row (UPDATE fila a fila: falta params.privilege para la tabla temporal), "
        "update_privilege_unverified (no se pudo comprobar params.privilege sin escribir) o "
        "update_openjson_unavailable (SQL Server con nivel de compatibilidad < 130: UPDATE fila a fila); con "
        "disable_indexes, indexes_postgresql/indexes_sqlserver/indexes_oracle (params.indexes), indexes_no_effect "
        "(params.engine: InnoDB en carga atómica o SQLite) o indexes_none; target_count_slow (el recuento de la "
        "tabla destino tardó params.seconds: la carga hará dos más; se pueden evitar con verify_counts=false); "
        "la interfaz ignora los códigos que no conoce",
    )
    params: dict[str, int | str] = {}


class BulkUnconvertibleOut(_Bulk):
    """Textos del fichero que no son del tipo de su columna: se envían como están y lo normal es que el motor falle."""

    column: str
    rows: int


class BulkPreviewOut(_Bulk):
    """Validación del fichero contra la tabla, filas afectadas, plan paralelo y SQL generado (sin ejecutar)."""

    table: str
    schema_name: str | None = Field(default=None, alias="schema")
    operation: Literal["insert", "update", "delete"]
    rows: int
    columns: list[str]
    mapping: dict[str, str]
    ignored_columns: list[str] = []
    primary_key: list[str] = []
    errors: list[str] = Field(description="Errores de validación: con alguno no se puede cargar")
    matches: int | None = Field(description="Filas del destino con la misma PK (las que update/delete tocarán)")
    unconvertible: list[BulkUnconvertibleOut] = Field(
        default=[],
        description="Columnas numéricas, lógicas o de fecha con textos que no lo son, y en cuántas filas (3.9.0); no "
        "impiden cargar",
    )
    timezone_dropped: list[str] = Field(
        default=[],
        description="Columnas que no guardan la zona y reciben fechas con ella: se guarda la hora local del fichero (3.9.0)",
    )
    target_rows: int | None = Field(
        description="Filas de la tabla destino (COUNT(*)); null sin verify_counts (3.1.0)",
    )
    verify_counts: bool = Field(
        default=True,
        description="La vista previa y la carga cuentan la tabla destino y comprueban lo confirmado (3.1.0); true en "
        "vistas previas anteriores",
    )
    parallel: BulkPlanOut
    sample: list[list[str | None]]
    sql_file: str | None = Field(description="Ruta del SQL generado dentro de outputs/ (null si hay errores)")
    sql_sample_rows: int | None = Field(
        default=None, description="El SQL es de muestra: solo las primeras N filas del fichero (null = SQL completo)"
    )
    memory_warning: bool = Field(
        default=False,
        description="Actualizar o borrar con un plan paralelo de más de un hilo y un fichero grande: la carga no atómica "
        "lo leerá entero en memoria",
    )
    performance_hints: list[BulkHintOut] = Field(
        default=[], description="Avisos de rendimiento (2.14.0); vacío en vistas previas anteriores"
    )
    disable_indexes: bool = Field(
        default=False,
        description="La carga desactivará los índices secundarios no únicos (2.15.0): al cargar, accept_index_ddl",
    )
    upload_filename: str | None = None
    target_engine: str
    structure_hash: str
    autoincrement_pk: list[str] = Field(
        default=[], description="Columnas de la PK que asigna la BD (AUTO_INCREMENT, SERIAL, IDENTITY), se carguen o no"
    )
    identity_always: list[str] = Field(
        default=[],
        description="Columnas cargadas GENERATED ALWAYS AS IDENTITY (PostgreSQL); sin override_identity son un error "
        "de validación",
    )


class BulkPartitionOut(_Bulk):
    index: int
    rows: int
    error: str | None = None


class BulkPkSyncOut(_Bulk):
    """Ajuste del contador de una columna PK tras el insert (``BulkCrud.sync_pk_sequences``)."""

    column: str
    status: Literal["synced", "skipped", "no_rows", "unsupported", "error"]
    max_value: int | None = None
    error: str | None = Field(default=None, description="Primera línea del error del motor, sin valores")


class BulkIndexResultOut(_Bulk):
    """Un índice desactivado y restaurado en la carga (``IndexActionResult`` de util_bbdd, W-15.2)."""

    index: str
    action: Literal["rebuilt", "recreated", "failed", "unsupported", "skipped"] = Field(
        description="rebuilt (SQL Server, Oracle), recreated (PostgreSQL; InnoDB), failed (ver error: el índice "
        "quedó por reconstruir), unsupported o skipped (no se desactivó; ver error)"
    )
    error: str | None = Field(default=None, description="Primera línea del error del motor, sin valores")


class BulkResultOut(_Bulk):
    """Resultado de ``bulk_apply``: filas confirmadas, filas del destino antes y después, rechazos y particiones."""

    operation: Literal["insert", "update", "delete"]
    table: str
    rows: int
    committed: int | None = Field(
        default=None,
        description="Filas enviadas y confirmadas según util_bbdd (también las apartadas); null en resultados anteriores "
        "a la 1.5.0",
    )
    matches: int | None = None
    target_rows_before: int | None = Field(description="Filas del destino antes de la carga; null sin verify_counts")
    target_rows_after: int | None = Field(
        description="Filas del destino tras la carga; null sin verify_counts o si no se pudieron contar (p. ej. "
        "read_timeout de MariaDB/MySQL en una tabla grande): la carga quedó confirmada pero sin verificar",
    )
    verified: bool | None = Field(
        default=None,
        description="El recuento del destino antes/después cuadra con committed (false: revisar); null si no se "
        "puede comprobar (sin verify_counts, rechazos, error, particiones fallidas o resultado anterior)",
    )
    verify_counts: bool = Field(
        default=True,
        description="Se contó la tabla destino antes y después (3.1.0); false: se desactivó en la vista previa",
    )
    rejected: int = 0
    error: str | None = Field(default=None, description="Primera línea del error del motor, sin valores de filas")
    cancelled: bool = Field(
        default=False,
        description="Se canceló entre lotes: en una sola transacción la carga se deshizo entera; en paralelo quedan "
        "las particiones terminadas (committed)",
    )
    parallel: BulkPlanOut
    partitions: list[BulkPartitionOut] = []
    pk_sync: list[BulkPkSyncOut] = Field(
        default=[], description="Ajuste del contador de la PK tras un insert; vacío si no se pidió o no hubo insert"
    )
    index_results: list[BulkIndexResultOut] = Field(
        default=[], description="Índices desactivados durante la carga (2.15.0); vacío si no se pidió"
    )
