"""Catálogo de operaciones que se pueden lanzar como ejecución y sus parámetros.

Cada operación declara un modelo Pydantic (``extra="forbid"``) que valida los parámetros al encolar; los campos con
``ubw_kind="connection"`` son alias de una conexión del proyecto y los ``ubw_kind="template"``, el id de una plantilla
de documento (``ubw_template_kind``: ``word``, ``excel`` o ``trace``, ADR-011); los ``ubw_kind="run"``, el id de una
ejecución anterior del proyecto (``ubw_run_operation``). La implementación vive en ``app/jobs/operations``.
Los campos con ``ubw_group`` se agrupan en el formulario; los ``Literal`` se ofrecen como opciones; los que tienen
``ubw_requires`` solo se muestran (y se envían) si ese booleano está activado; si no, se usa su valor por defecto.
Fase 3: ``noop``. Fase 5: ``documentation`` y ``relationship_graph``. Fase 6: ``compare``.
Fase 7: ``migrate_plan`` y ``migrate_apply`` (este no sale en el formulario genérico: se lanza desde el plan).
Fase 8: ``dump_preview`` (modo seco) y ``dump_apply`` (se lanza desde la vista previa); desde la 1.4.0,
``dump_restore`` (se lanza desde un volcado con constraints sin restaurar, o lo encola el worker).
Fase 9: ``bulk_preview`` y ``bulk_apply`` (carga desde fichero; las dos se lanzan desde el asistente de carga).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Annotated, Any, Final, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from pydantic_core import PydanticCustomError

from app.core.errors import field_error
from app.domain.runs.errors import RunParamsError, UnknownOperationError
from app.i18n import Msg, has_key

ALIAS_PATTERN = r"^[a-z0-9_-]{1,32}$"
ParamType = Literal["string", "integer", "float", "boolean", "connection", "template", "run"]
ULID_PATTERN = r"^[0-9A-HJKMNP-TV-Z]{26}$"
#: Idioma de los documentos e informes que genera util_bbdd (5.10.0, ``locale``); no el de la interfaz.
OutputLocale = Literal["es", "en"]


class NoopParams(BaseModel):
    """Job de prueba: pasos con espera, fallo opcional y prueba opcional de una conexión del proyecto."""

    model_config = ConfigDict(extra="forbid")

    steps: int = Field(default=3, ge=1, le=20, description="Número de pasos (progreso por paso).")
    step_seconds: float = Field(default=1.0, ge=0, le=30, description="Espera de cada paso, en segundos.")
    fail: bool = Field(default=False, description="Termina en error a propósito (prueba de fallos).")
    connection: str | None = Field(
        default=None,
        pattern=ALIAS_PATTERN,
        description="Alias de una conexión del proyecto que se prueba desde el worker (opcional).",
        json_schema_extra={"ubw_kind": "connection"},
    )


def _connection(description: str) -> Any:
    return Field(pattern=ALIAS_PATTERN, description=description, json_schema_extra={"ubw_kind": "connection"})


def _group(group: str, default: Any, description: str, *, requires: str | None = None, **extra: Any) -> Any:
    schema_extra: dict[str, Any] = {"ubw_group": group, **({"ubw_requires": requires} if requires else {})}
    return Field(default=default, description=description, json_schema_extra=schema_extra, **extra)


def _locale(description: str) -> Any:
    return _group("output", "es", description)


def _template(kind: str, description: str, *, group: str = "templates", requires: str | None = None) -> Any:
    schema_extra: dict[str, Any] = {"ubw_group": group, "ubw_kind": "template", "ubw_template_kind": kind}
    if requires:
        schema_extra["ubw_requires"] = requires
    return Field(default=None, pattern=ULID_PATTERN, description=description, json_schema_extra=schema_extra)


#: Nombres de schema y tabla: identificadores (con ``$``, ``#``, ``.``, ``-`` y espacios), sin comillas ni ``;``, porque
#: util_bbdd puede usarlos en el SQL de sus consultas de catálogo.
OBJECT_NAME_PATTERN = r"^[\w$#][\w$#. -]{0,127}$"

SCHEMA_DESCRIPTION = (
    "Schema a documentar; vacío = el de la conexión. MySQL/MariaDB: la base de datos. Oracle: solo el del usuario de "
    "la conexión."
)


#: Título del sitio Markdown: texto de una línea, sin caracteres de control.
SITE_NAME_PATTERN = r"^[^\x00-\x1f\x7f]{1,100}$"

#: Patrones del filtro de tablas (util_bbdd 5.5.0): texto de una línea, separados por comas.
FILTER_PATTERNS_PATTERN = r"^[^\x00-\x1f\x7f]{1,2000}$"
#: Límites de util_bbdd (``TableFilter``): se validan aquí para dar el error en el formulario.
MAX_FILTER_PATTERNS = 100
MAX_FILTER_PATTERN_LENGTH = 128


def split_patterns(value: str | None) -> tuple[str, ...]:
    """Patrones de ``table_include``/``table_exclude``: separados por comas, sin vacíos ni repetidos."""
    if not value:
        return ()
    return tuple(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))


def normalize_filter_patterns(params: Any) -> None:
    """``table_include``/``table_exclude`` dentro de los límites de util_bbdd; normalizados (sin vacíos ni repetidos).

    Lo comparten la documentación, el plan de migración y la vista previa del volcado (1.19.0).

    Raises:
        ValueError: Más de :data:`MAX_FILTER_PATTERNS` patrones o uno de más de :data:`MAX_FILTER_PATTERN_LENGTH`.
    """
    for name in ("table_include", "table_exclude"):
        patterns = split_patterns(getattr(params, name))
        if len(patterns) > MAX_FILTER_PATTERNS:
            raise PydanticCustomError(
                "runs.filter_too_many_patterns",
                "{field}: como máximo {max} patrones",
                {"field": name, "max": MAX_FILTER_PATTERNS},
            )
        too_long = next((p for p in patterns if len(p) > MAX_FILTER_PATTERN_LENGTH), None)
        if too_long is not None:
            raise PydanticCustomError(
                "runs.filter_pattern_too_long",
                "{field}: patrón de más de {max} caracteres: {pattern}…",
                {"field": name, "max": MAX_FILTER_PATTERN_LENGTH, "pattern": too_long[:40]},
            )
        setattr(params, name, ", ".join(patterns) or None)


def _filter_field(description: str) -> Any:
    return _group("filter", None, description, pattern=FILTER_PATTERNS_PATTERN)


#: Ayuda común de los patrones de ``table_include``.
_INCLUDE_HELP = "separados por comas (MVG_*, COB_*). * es cualquier texto, ? un carácter; no distingue mayúsculas."
#: Ayuda de ``table_exclude``.
_EXCLUDE_HELP = "Patrones que se quitan aunque casen con los de incluir (*_BAK, TMP_*). Vacío = ninguno."


class DocumentationParams(BaseModel):
    """Documentación de un schema con ``DatabaseDocumentation`` de util_bbdd (Word, Excel, HTML y/o Markdown)."""

    connection: str = _connection("Alias de la conexión del proyecto que se documenta.")
    schema_name: str | None = Field(
        default=None, pattern=OBJECT_NAME_PATTERN, description=SCHEMA_DESCRIPTION, alias="schema"
    )
    word: bool = _group("formats", True, "Documento Word (.docx).")
    excel: bool = _group("formats", True, "Libro Excel (.xlsx).")
    html: bool = _group("formats", True, "Sitio HTML navegable.")
    markdown: bool = _group(
        "formats",
        False,
        "Carpeta Markdown: una página por objeto, diagramas de Mermaid (sin Graphviz), catálogo JSON, ficheros para "
        "IA y zensical.toml.",
    )
    locale: OutputLocale = _locale(
        "Idioma de los documentos: títulos, secciones, cabeceras y separadores de números. Los nombres, comentarios y "
        "DDL de la base de datos no se traducen."
    )
    tables: bool = _group("tables", True, "Documentar las tablas.")
    table_columns: bool = _group("tables", True, "Columnas de cada tabla.")
    table_keys: bool = _group("tables", True, "Claves primarias, foráneas y únicas.")
    table_indexes: bool = _group("tables", True, "Índices, con su orden, prefijo, INCLUDE y condición.")
    table_checks: bool = _group("tables", True, "Restricciones CHECK.")
    table_ddl: bool = _group("tables", False, "DDL de cada tabla.")
    views: bool = _group("views", True, "Documentar las vistas (columnas).")
    view_ddl: bool = _group("views", False, "DDL de cada vista.")
    routines: bool = _group("routines", False, "Procedimientos y funciones.")
    triggers: bool = _group("triggers", True, "Triggers del schema: tabla, momento, eventos y si están activos.")
    trigger_code: bool = _group("triggers", False, "Código de cada trigger. Puede contener lógica o valores sensibles.")
    sequences: bool = _group("sequences", True, "Secuencias del schema (MySQL y SQLite no tienen).")
    table_include: str | None = _group(
        "filter",
        None,
        "Patrones de las tablas y vistas que se documentan, separados por comas (MVG_*, COB_*). * es cualquier texto, ? "
        "un carácter; no distingue mayúsculas. Vacío = todas.",
        pattern=FILTER_PATTERNS_PATTERN,
    )
    table_exclude: str | None = _group(
        "filter",
        None,
        "Patrones que se quitan aunque casen con los de incluir (*_BAK, TMP_*). Vacío = ninguno.",
        pattern=FILTER_PATTERNS_PATTERN,
    )
    table_frontier: bool = _group(
        "filter",
        True,
        "Listar la frontera: tablas de fuera unidas por FK a las documentadas (en la portada del Markdown y en el "
        "resumen de la ejecución). Se ven en los diagramas, sin ficha propia.",
    )
    database_info: bool = _group("extra", True, "Versión y datos generales de la BD.")
    storage: bool = _group("extra", False, "Inventario de almacenamiento.")
    engine_conditions: bool = _group("extra", False, "Condiciones del motor (readiness).")
    charset: bool = _group("extra", False, "Charset y collation.")
    graphs: bool = _group(
        "graphs", True, "Diagramas de relaciones: en Word y HTML con Graphviz; en Markdown, con Mermaid."
    )
    graph_depth: int = _group(
        "graphs",
        1,
        "Niveles de relación en cada sentido. 1 = las tablas unidas directamente por una FK: con «ambas» direcciones, "
        "el diagrama de B en A → B → C muestra las tres tablas (un nivel hacia cada lado).",
        ge=1,
        le=3,
    )
    graph_direction: Literal["both", "outgoing", "incoming"] = _group(
        "graphs", "both", "Relaciones que muestra cada diagrama."
    )
    graph_columns: Literal["relations_first", "relations", "all", "compact"] = _group(
        "graphs",
        "relations_first",
        "Columnas en cada tabla del diagrama: primero las de relación y luego el resto, solo las de relación, todas "
        "o ninguna.",
    )
    graph_max_columns: int = _group("graphs", 8, "Columnas máximas por tabla del diagrama.", ge=1, le=50)
    graph_data_types: bool = _group(
        "graphs", False, "Mostrar el tipo de cada columna en el diagrama (Word y HTML; Markdown siempre los muestra)."
    )
    graph_orthogonal: bool = _group(
        "graphs",
        True,
        "Relaciones en ángulo recto; desactívalo (curvas) si Graphviz no puede dibujar algún diagrama (GAPS G39). No "
        "aplica al Markdown.",
    )
    tables_per_document: int = _group("layout", 50, "Tablas por documento Word.", requires="word", ge=1, le=500)
    html_items_per_page: int = _group(
        "layout", 15, "Elementos por página del índice HTML.", requires="html", ge=5, le=100
    )
    word_template: str | None = _template(
        "word",
        "Plantilla Word del proyecto o global; vacío = formato por defecto. Con plantilla se respeta su "
        "orientación y su contenido se repite en cada documento.",
    )
    excel_template: str | None = _template(
        "excel",
        "Plantilla Excel del proyecto o global (tema, encabezado y pie, estilo de tabla); vacío = formato por defecto.",
    )
    markdown_site_name: str | None = _group(
        "markdown",
        None,
        "Título del sitio Markdown; vacío = «Documentación de <base de datos>».",
        requires="markdown",
        pattern=SITE_NAME_PATTERN,
    )
    markdown_diagram_depth: int = _group(
        "markdown",
        2,
        "Tope de niveles de los diagramas Markdown: se usa el menor entre este y «Niveles de relación» (con 1 y 2, el "
        "Markdown usa 1). Cuenta en cada sentido, como «Niveles de relación».",
        requires="markdown",
        ge=1,
        le=3,
    )
    trace_map: str | None = _template(
        "trace",
        "Mapa de trazabilidad (.toml o .json) del proyecto o global: enlaza tablas, vistas, rutinas y columnas con "
        "código, documentos y requisitos. Si no es válido, la ejecución falla con todos sus errores.",
        group="markdown",
        requires="markdown",
    )
    markdown_previous_run: str | None = Field(
        default=None,
        pattern=ULID_PATTERN,
        description="Documentación anterior de la misma conexión y schema con Markdown: añade la página de cambios y "
        "el visor de diferencias.",
        json_schema_extra={
            "ubw_group": "markdown",
            "ubw_kind": "run",
            "ubw_run_operation": "documentation",
            "ubw_requires": "markdown",
        },
    )

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _filter_patterns(self) -> DocumentationParams:
        """Patrones del filtro dentro de los límites de util_bbdd; normalizados (sin vacíos ni repetidos)."""
        normalize_filter_patterns(self)
        return self

    @model_validator(mode="after")
    def _one_format(self) -> DocumentationParams:
        if not (self.word or self.excel or self.html or self.markdown):
            raise PydanticCustomError(
                "runs.documentation_no_format", "Elige al menos un formato (Word, Excel, HTML o Markdown)."
            )
        # Una plantilla de un formato que no se genera no se usa: se descarta para no bloquear su borrado.
        if not self.word:
            self.word_template = None
        if not self.excel:
            self.excel_template = None
        if not self.markdown:  # las opciones del Markdown, igual
            self.markdown_site_name = self.trace_map = self.markdown_previous_run = None
            self.markdown_diagram_depth = 2
        elif self.markdown_site_name is not None:
            self.markdown_site_name = self.markdown_site_name.strip() or None
        return self


class RelationshipGraphParams(BaseModel):
    """Grafo de relaciones de una tabla (o de todas) con ``GraphvizRelationshipGraphExt`` de util_bbdd."""

    connection: str = _connection("Alias de la conexión del proyecto.")
    schema_name: str | None = Field(
        default=None, pattern=OBJECT_NAME_PATTERN, description=SCHEMA_DESCRIPTION, alias="schema"
    )
    table: str | None = Field(
        default=None,
        pattern=OBJECT_NAME_PATTERN,
        description="Tabla central; vacío = un grafo por cada tabla con relaciones.",
    )
    max_depth: int = _group("graph", 1, "Niveles de relación.", ge=1, le=5)
    direction: Literal["both", "outgoing", "incoming"] = _group("graph", "both", "Relaciones a mostrar.")
    column_mode: Literal["relations", "relations_first", "compact", "all"] = _group(
        "graph",
        "relations",
        "Columnas en cada tabla: solo las de relación, primero las de relación y luego el resto, ninguna o todas.",
    )
    max_columns: int = _group("graph", 8, "Columnas máximas por tabla.", ge=1, le=50)
    show_data_types: bool = _group("graph", False, "Mostrar el tipo de cada columna.")
    orthogonal_edges: bool = _group(
        "graph", True, "Relaciones en ángulo recto; desactívalo (curvas) si Graphviz no puede dibujar el grafo."
    )
    max_subnodes: int = _group(
        "graph", 10, "Tablas relacionadas por imagen (las demás van en otras imágenes).", ge=2, le=50
    )
    format: Literal["svg", "png"] = _group("graph", "svg", "Formato de imagen.")
    table_include: str | None = _filter_field(
        f"Sin tabla central: patrones de las tablas que tienen grafo, {_INCLUDE_HELP} Vacío = todas. Sus tablas "
        "relacionadas se dibujan aunque no casen."
    )
    table_exclude: str | None = _filter_field(_EXCLUDE_HELP)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _filter_patterns(self) -> RelationshipGraphParams:
        """Patrones (util_bbdd 6.0.0, G60) dentro de sus límites; solo sin tabla central."""
        normalize_filter_patterns(self)
        if self.table and (self.table_include or self.table_exclude):
            raise PydanticCustomError(
                "runs.graph_table_or_patterns",
                "Indica una tabla central o los patrones de incluir/excluir, no los dos.",
            )
        return self


COMPARE_SCHEMA_DESCRIPTION = (
    "Schema; vacío = el de la conexión. MySQL/MariaDB: la base de datos. Oracle: el usuario dueño de las tablas."
)


class CompareParams(BaseModel):
    """Comparación de esquemas con ``SchemaComparator`` de util_bbdd e informes con ``SchemaDiffReporter``."""

    source_connection: str = _connection("Conexión origen (la referencia).")
    source_schema: str | None = Field(default=None, pattern=OBJECT_NAME_PATTERN, description=COMPARE_SCHEMA_DESCRIPTION)
    target_connection: str = _connection("Conexión destino (la que se compara con el origen).")
    target_schema: str | None = Field(default=None, pattern=OBJECT_NAME_PATTERN, description=COMPARE_SCHEMA_DESCRIPTION)
    tables: bool = _group("scope", True, "Tablas y columnas.")
    indexes: bool = _group("scope", True, "Índices (con tablas).", requires="tables")
    foreign_keys: bool = _group("scope", True, "Claves foráneas (con tablas).", requires="tables")
    comments: bool = _group("scope", True, "Comentarios de tablas y columnas (con tablas).", requires="tables")
    views: bool = _group("scope", True, "Vistas.")
    routines: bool = _group("scope", False, "Procedimientos y funciones (no en HSQLDB ni SQLite).")
    html: bool = _group("reports", True, "Informe HTML.")
    excel: bool = _group("reports", True, "Libro Excel.")
    word: bool = _group("reports", False, "Documento Word.")
    markdown: bool = _group("reports", True, "Markdown.")
    sql: bool = _group("reports", True, "Script SQL de nivelación (solo se genera; no se ejecuta).")
    locale: OutputLocale = _locale("Idioma de los informes (en el script SQL, solo de los comentarios).")
    sql_dialect: Literal["auto", "generic", "mariadb", "mysql", "postgresql", "sqlserver", "oracle", "sqlite"] = _group(
        "reports", "auto", "Dialecto del script SQL; auto = el del motor destino.", requires="sql"
    )

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _something_to_compare(self) -> CompareParams:
        if not (self.tables or self.views or self.routines):
            raise PydanticCustomError("runs.compare_nothing", "Elige al menos tablas, vistas o rutinas.")
        return self


RUN_ID_PATTERN = r"^[0-9A-HJKMNP-TV-Z]{26}$"
_CHARSET_PATTERN = r"^[A-Za-z0-9_]{1,64}$"
#: Collation de PostgreSQL: ``es_ES.utf8``, ``C``, ``es-x-icu``, ``ca_ES@valencia``.
PG_COLLATION_PATTERN = r"^[A-Za-z][A-Za-z0-9_.@-]{0,62}$"
MigrationEngine = Literal["mariadb", "mysql", "sqlserver", "postgresql", "oracle"]


#: ``type_overrides`` de ``migrate_plan``: pares ``TIPO=TIPO DESTINO`` separados por ``;`` (util_bbdd 6.0.0).
TYPE_OVERRIDES_PATTERN = r"^[A-Za-z0-9_ (),=;]{1,1000}$"
#: Versión del motor destino (util_bbdd 9.1.0): números separados por puntos (``10.11``, ``23``, ``16.0``).
TARGET_VERSION_PATTERN = r"^\d{1,4}(\.\d{1,4}){0,3}$"
_TYPE_NAME = r"[A-Za-z][A-Za-z0-9_ (),]{0,63}"
#: ``column_overrides`` de ``migrate_plan``: pares ``TABLA.COLUMNA=TIPO DESTINO`` separados por ``;`` (util_bbdd 9.1.0).
COLUMN_OVERRIDES_PATTERN = r"^[\w$# (),.=;]+$"
_COLUMN_KEY = r"[\w$#]{1,128}(\.[\w$#]{1,128}){1,2}"


def parse_type_overrides(value: str | None) -> dict[str, str]:
    """``"DATETIME=TIMESTAMP; TIME=INTERVAL DAY TO SECOND"`` → ``{"DATETIME": "TIMESTAMP", ...}`` (tipos en mayúsculas).

    Raises:
        PydanticCustomError: Un par sin ``=``, con un tipo vacío o repetido.
    """
    result: dict[str, str] = {}
    for part in (value or "").split(";"):
        if not part.strip():
            continue
        source, sep, target = part.partition("=")
        source, target = " ".join(source.split()).upper(), " ".join(target.split()).upper()
        if not sep or not re.fullmatch(_TYPE_NAME, source) or not re.fullmatch(_TYPE_NAME, target):
            raise PydanticCustomError(
                "runs.type_overrides_invalid", "Tipos de datos: «{part}» no es TIPO=TIPO DESTINO", {"part": part[:60]}
            )
        if source in result:
            raise PydanticCustomError(
                "runs.type_overrides_repeated", "Tipos de datos: {source} aparece dos veces", {"source": source}
            )
        result[source] = target
    return result


def parse_column_overrides(value: str | None) -> dict[str, str]:
    """``"clientes.nombre=VARCHAR2(4000 CHAR); s.t.c=TIMESTAMP"`` → ``{"clientes.nombre": "VARCHAR2(4000 CHAR)", ...}``.

    La clave (``TABLA.COLUMNA`` o ``ESQUEMA.TABLA.COLUMNA``) conserva sus mayúsculas: util_bbdd la busca tal cual y,
    si no la encuentra, sin distinguirlas; el tipo pasa a mayúsculas.

    Raises:
        PydanticCustomError: Un par sin ``=``, con una clave que no es ``TABLA.COLUMNA``, un tipo vacío o una columna
            repetida (sin distinguir mayúsculas).
    """
    result: dict[str, str] = {}
    seen: set[str] = set()
    for part in (value or "").split(";"):
        if not part.strip():
            continue
        key, sep, target = part.partition("=")
        key, target = "".join(key.split()), " ".join(target.split()).upper()
        if not sep or not re.fullmatch(_COLUMN_KEY, key) or not re.fullmatch(_TYPE_NAME, target):
            raise PydanticCustomError(
                "runs.column_overrides_invalid",
                "Tipo por columna: «{part}» no es TABLA.COLUMNA=TIPO DESTINO",
                {"part": part[:60]},
            )
        if key.casefold() in seen:
            raise PydanticCustomError(
                "runs.column_overrides_repeated", "Tipo por columna: {key} aparece dos veces", {"key": key}
            )
        seen.add(key.casefold())
        result[key] = target
    return result


class MigratePlanParams(BaseModel):
    """Plan de migración DDL con ``MigrationPlanner`` de util_bbdd: solo lee el origen (ADR-008)."""

    source_connection: str = _connection("Conexión origen (Oracle, MariaDB, MySQL, SQL Server o PostgreSQL).")
    source_schema: str | None = Field(
        default=None, pattern=OBJECT_NAME_PATTERN, description="Schema a migrar; vacío = el de la conexión."
    )
    target_engine: MigrationEngine = Field(description="Motor destino (distinto del origen).")
    view_strategy: Literal["auto", "transpile", "passthrough"] = _group(
        "general", "auto", "Vistas: reescribirlas al dialecto destino (auto/transpile) o copiarlas sin cambios."
    )
    target_version: str | None = _group(
        "general",
        None,
        "Versión del motor destino (p. ej. 10.11, 23, 16.0): limita los tipos elegibles a los que tiene; vacío = no se "
        "comprueba la versión.",
        pattern=TARGET_VERSION_PATTERN,
    )
    number_fallback: Literal["DOUBLE", "DECIMAL(38,10)", "DECIMAL(18,4)", "NUMERIC"] = _group(
        "general",
        "DOUBLE",
        "Tipo destino para NUMBER de Oracle sin precisión (origen Oracle); NUMERIC es el decimal exacto más amplio del "
        "destino.",
    )
    numeric_fallback: Literal["DECIMAL(38,10)", "NUMERIC", "DOUBLE"] = _group(
        "general",
        "DECIMAL(38,10)",
        "Tipo destino para NUMERIC/DECIMAL de PostgreSQL sin precisión (origen PostgreSQL); NUMERIC es el decimal "
        "exacto más amplio del destino.",
    )
    charset: str | None = _group(
        "mysql",
        None,
        "CHARACTER SET de las tablas (destino MariaDB/MySQL); vacío = el de la base de datos (hasta la 3.14.0, utf8mb4).",
        pattern=_CHARSET_PATTERN,
    )
    collation: str | None = _group(
        "mysql",
        None,
        "COLLATE de las tablas (destino MariaDB/MySQL); vacío = la de la base de datos o, si se indica el charset, la "
        "que el servidor tiene por defecto para él.",
        pattern=_CHARSET_PATTERN,
    )
    storage_engine: str = _group(
        "mysql", "InnoDB", "Motor de almacenamiento (destino MariaDB/MySQL).", pattern=r"^[A-Za-z]{1,32}$"
    )
    int_display_width: int = _group("mysql", 11, "Ancho de INT (Oracle → MariaDB; 0 = sin ancho).", ge=0, le=255)
    mariadb_row_size: Literal["fit", "warn"] = _group(
        "mysql",
        "fit",
        "Tabla cuya fila no cabe en MariaDB/MySQL (65535 bytes o la página de InnoDB, error 1118; util_bbdd 9.3.0): "
        "fit pasa columnas de texto o binario a TEXT/BLOB hasta que quepa; warn deja los tipos y avisa.",
    )
    sql_server_collation: str | None = _group(
        "sqlserver", None, "COLLATE por columna (destino SQL Server); vacío = la de la BD.", pattern=_CHARSET_PATTERN
    )
    pg_schema: str | None = _group(
        "postgresql", None, "Schema destino (destino PostgreSQL; emite SET search_path).", pattern=OBJECT_NAME_PATTERN
    )
    pg_collation: str | None = _group(
        "postgresql",
        None,
        "COLLATE de las columnas de texto (destino PostgreSQL), como está en pg_collation (es_ES.utf8, C); vacío = la "
        "de la base de datos.",
        pattern=PG_COLLATION_PATTERN,
    )
    oracle_identity_mode: Literal["sequence_trigger", "identity"] = _group(
        "oracle", "sequence_trigger", "Autoincrementales en destino Oracle: secuencia + trigger o IDENTITY."
    )
    oracle_length_semantics: Literal["CHAR", "BYTE"] = _group(
        "oracle",
        "CHAR",
        "Longitud de VARCHAR2 en destino Oracle: en caracteres, como el origen (CHAR), o en bytes según "
        "NLS_LENGTH_SEMANTICS (BYTE, como hasta util_bbdd 9.0).",
    )
    oracle_max_string_size: Literal["4000", "32767"] = _group(
        "oracle",
        "4000",
        "MAX_STRING_SIZE de la BD Oracle destino: STANDARD (4000) o EXTENDED (32767). Con 32767 el texto largo puede "
        "ir a VARCHAR2(32767 CHAR) en lugar de CLOB y el binario, a RAW hasta 32767 bytes en lugar de BLOB (con 4000, "
        "RAW hasta 2000).",
    )
    table_include: str | None = _filter_field(
        f"Patrones de las tablas y vistas que se migran, {_INCLUDE_HELP} Vacío = todas. Las rutinas no se filtran."
    )
    table_exclude: str | None = _filter_field(_EXCLUDE_HELP)
    type_overrides: str | None = _group(
        "types",
        None,
        "Tipo destino elegido por tipo origen (TIPO=TIPO DESTINO separados por «;»), entre las alternativas del par de "
        "motores; vacío = los tipos por defecto.",
        pattern=TYPE_OVERRIDES_PATTERN,
    )
    column_overrides: str | None = _group(
        "types",
        None,
        "Tipo destino elegido por columna (TABLA.COLUMNA=TIPO DESTINO separados por «;»), entre las alternativas de su "
        "tipo origen; gana al tipo elegido por tipo origen. El plan propone las columnas que lo admiten (util_bbdd "
        "9.1.0); vacío = ninguna.",
        pattern=COLUMN_OVERRIDES_PATTERN,
        max_length=4000,
    )
    locale: OutputLocale = _locale(
        "Idioma de los informes Excel del plan y de lo que se haga con él: modo seco, aplicar y borrar lo creado."
    )

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _filter_patterns(self) -> MigratePlanParams:
        """Patrones del filtro (util_bbdd 5.9.0) dentro de sus límites y normalizados; tipos elegidos normalizados."""
        normalize_filter_patterns(self)
        overrides = parse_type_overrides(self.type_overrides)
        self.type_overrides = "; ".join(f"{k}={v}" for k, v in overrides.items()) or None
        columns = parse_column_overrides(self.column_overrides)
        self.column_overrides = "; ".join(f"{k}={v}" for k, v in columns.items()) or None
        return self


class MigrateApplyParams(BaseModel):
    """Modo seco o aplicación de un plan ``migrate_plan`` en una conexión destino (ADR-008).

    ``apply`` exige un ``dry_run_run`` correcto reciente del mismo plan, conexión y base, y ``confirm``.
    """

    plan_run: str = Field(pattern=RUN_ID_PATTERN, description="Ejecución migrate_plan que se aplica.")
    target_connection: str = _connection("Conexión destino (no de solo lectura, del motor del plan).")
    target_database: str | None = Field(
        default=None,
        pattern=OBJECT_NAME_PATTERN,
        description="Base de datos destino en el servidor de la conexión (MariaDB, MySQL, PostgreSQL y SQL Server); "
        "vacío = la de la conexión.",
    )
    mode: Literal["dry_run", "apply"] = Field(default="dry_run", description="Modo seco (sin cambios) o aplicar.")
    dry_run_run: str | None = Field(
        default=None, pattern=RUN_ID_PATTERN, description="Modo seco correcto previo (obligatorio para aplicar)."
    )
    on_error: Literal["stop", "continue", "undo"] = Field(
        default="stop",
        description="Si falla una sentencia al aplicar: parar, continuar con las demás, o continuar y al final borrar "
        "lo que creó esta ejecución (undo).",
    )
    skip_missing_references: bool = Field(
        default=False,
        description="No crear las claves foráneas a tablas que faltan en el destino; quedan en pendientes.sql.",
    )
    confirm: str | None = Field(
        default=None,
        max_length=200,
        description="Escrito a mano para aplicar: el alias de la conexión o, si se eligió otra base, alias/base.",
    )

    model_config = ConfigDict(extra="forbid")


class MigrateUndoParams(BaseModel):
    """Borrar lo que creó una ``migrate_apply`` fallida o cancelada (ADR-008), en la misma conexión y base.

    ``dry_run`` solo mira qué se borraría; ``apply`` exige uno correcto y reciente de la misma aplicación y ``confirm``.
    """

    apply_run: str = Field(pattern=RUN_ID_PATTERN, description="Aplicación migrate_apply cuyo resultado se borra.")
    mode: Literal["dry_run", "apply"] = Field(default="dry_run", description="Ver qué se borraría o borrarlo.")
    dry_run_run: str | None = Field(
        default=None, pattern=RUN_ID_PATTERN, description="Comprobación previa correcta (obligatoria para borrar)."
    )
    confirm: str | None = Field(
        default=None,
        max_length=200,
        description="Escrito a mano para borrar: el alias de la conexión o, si se eligió otra base, alias/base.",
    )

    model_config = ConfigDict(extra="forbid")


#: Lista de tablas separadas por comas (nombres de objeto, sin comillas ni ``;``). Sin ``.``: las tablas se buscan en
#: el schema del formulario, no como ``schema.tabla``.
TABLES_PATTERN = r"^\s*[\w$#-]+(\s*,\s*[\w$#-]+)*\s*$"


class DumpPreviewParams(BaseModel):
    """Vista previa (modo seco) de un volcado de datos: solo lee origen y destino (ADR-009)."""

    source_connection: str = _connection("Conexión origen (de donde se leen las filas).")
    source_schema: str | None = Field(
        default=None, pattern=OBJECT_NAME_PATTERN, description="Schema origen; vacío = el de la conexión."
    )
    target_connection: str = _connection("Conexión destino (donde se escriben; sus tablas deben existir).")
    target_schema: str | None = Field(
        default=None, pattern=OBJECT_NAME_PATTERN, description="Schema destino; vacío = el de la conexión."
    )
    tables: str | None = _group(
        "filter",
        None,
        "Lista exacta de tablas a volcar separadas por comas (avisa si alguna no existe); vacío = todas las del origen. "
        "No se combina con los patrones.",
        max_length=4000,
        pattern=TABLES_PATTERN,
    )
    table_include: str | None = _filter_field(f"Patrones de las tablas que se vuelcan, {_INCLUDE_HELP} Vacío = todas.")
    table_exclude: str | None = _filter_field(_EXCLUDE_HELP)
    truncate_target: bool = _group(
        "load", False, "Vaciar las tablas destino antes de cargar (si no, las filas se añaden)."
    )
    sync_pk_sequences: bool = _group("load", True, "Ajustar secuencias/IDENTITY/AUTO_INCREMENT al máximo cargado.")
    read_consistency: Literal["off", "snapshot"] = _group(
        "load",
        "off",
        "Leer todas las tablas del origen tal como estaban en un mismo momento, aunque otra aplicación escriba durante "
        "el volcado. Salvo en PostgreSQL, el origen se lee tabla por tabla, sin paralelo; no usa la copia en el "
        "servidor. Si el origen no lo permite, falla sin escribir nada.",
    )
    locale: OutputLocale = _locale(
        "Idioma de los informes Excel de la vista previa y del volcado (nombres de hoja, cabeceras y textos)."
    )
    on_error: Literal["raise", "isolate"] = _group(
        "errors", "raise", "Filas que el destino no admite: fallar la tabla o apartarlas a un CSV de rechazos."
    )
    max_rejects: int | None = _group(
        "errors", None, "Rechazos máximos por tabla (con «apartar»); vacío = sin límite.", ge=1, le=1_000_000
    )
    chunk_size: int = _group("performance", 5000, "Filas por lote de lectura y escritura.", ge=100, le=100_000)
    max_parallel_tables: int = _group("performance", 1, "Tablas independientes en paralelo.", ge=1, le=4)
    manage_indexes: Literal["none", "secondary", "all"] = _group(
        "performance",
        "none",
        "Índices del destino durante la carga: no tocarlos; desactivar los secundarios no únicos y reconstruirlos; o "
        "también los únicos y PK/UNIQUE, sin comprobar la unicidad hasta reconstruirlos (exige vaciar el destino y "
        "fallar la tabla ante filas no admitidas).",
    )
    parallel_pk_ranges: Literal["1", "auto"] = _group(
        "performance",
        "1",
        "Partir cada tabla por rangos de su PK entera y cargarlos en paralelo: no, o automático (util_bbdd decide por "
        "motor destino y filas; hoy solo particiona hacia SQL Server con 3,5 M de filas o más).",
    )
    commit_every_n_chunks: int | None = _group(
        "performance",
        None,
        "Confirmar cada N lotes en lugar de una transacción por tabla (acota undo/log; una tabla deja de ser "
        "atómica). Vacío = una transacción por tabla.",
        ge=1,
        le=100_000,
    )
    row_count: Literal["exact", "estimate"] = _group(
        "performance",
        "exact",
        "Filas de la vista previa: contarlas (COUNT(*) en cada tabla) o estimarlas con las estadísticas del motor, sin "
        "recorrer las tablas (rápido en tablas grandes; puede estar desfasado). Las tablas sin estadísticas se cuentan.",
    )
    server_side_copy: Literal["off", "auto"] = _group(
        "performance",
        "off",
        "Mismo motor en origen y destino: copiar cada tabla dentro del servidor (INSERT … SELECT) si se comprueba que los "
        "dos lados son el mismo servidor; si no, por la vía normal, y el resultado dice por qué. Solo con «Fallar la "
        "tabla»; esas tablas no tienen registro en la auditoría de la carga.",
    )
    max_chunk_mb: int | None = _group(
        "performance",
        None,
        "Tope aproximado de MiB por lote de lectura: con LOB grandes, menos filas por lote (menos memoria y paquetes "
        "más pequeños hacia MySQL/MariaDB). Vacío = «Filas por lote».",
        ge=1,
        le=1024,
    )
    type_check: Literal["warn", "strict", "off"] = _group(
        "data",
        "warn",
        "Tipos de origen y destino: avisar en la vista previa de lo que puede no caber o perderse (recortes, LOB a "
        "texto, zona horaria, tipos que no se leen), fallar antes de escribir si hay alguno, o no comprobarlos.",
    )
    profile_data: bool = _group(
        "data",
        False,
        "Al comprobar los tipos, medir el texto más largo del origen (recorre las columnas): solo se avisa del recorte "
        "si de verdad no cabe.",
    )
    timezone_policy: Literal["naive", "utc", "offset_text"] = _group(
        "data",
        "naive",
        "Fechas con zona horaria del origen: como hasta ahora (hora local), en UTC o como texto ISO 8601 con el desfase.",
    )
    empty_string_policy: Literal["null", "space", "error"] = _group(
        "data",
        "null",
        "Destino Oracle (guarda la cadena vacía como NULL): dejar NULL, escribir un espacio o fallar la tabla.",
    )
    nan_policy: Literal["null", "error", "keep"] = _group(
        "data",
        "null",
        "NaN en columnas numéricas: NULL, fallar la tabla o escribirlo (solo destinos que lo admiten).",
    )
    zero_date_policy: Literal["error", "null"] = _group(
        "data",
        "error",
        "Origen MariaDB/MySQL: fechas cero (0000-00-00): dejar que el destino las rechace o escribir NULL.",
    )
    unsupported_columns: Literal["error", "skip", "as_text"] = _group(
        "data",
        "error",
        "Columnas de un tipo que el volcado no sabe leer: intentarlo como hasta ahora, omitirlas o leerlas como texto.",
    )
    bfile_mode: Literal["path", "content", "skip"] = _group(
        "data",
        "path",
        "Origen Oracle, columnas BFILE: la ruta (DIRECTORIO/fichero) como texto, el contenido del fichero (destino "
        "binario; el directorio debe ser legible) u omitirlas.",
    )

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _filter_patterns(self) -> DumpPreviewParams:
        """Lista exacta o patrones (util_bbdd 5.9.0), no los dos; patrones dentro de sus límites y normalizados."""
        normalize_filter_patterns(self)
        if (self.tables or "").strip() and (self.table_include or self.table_exclude):
            raise PydanticCustomError(
                "runs.dump_tables_or_patterns",
                "Indica la lista exacta de tablas o los patrones de incluir/excluir, no los dos.",
            )
        return self

    @model_validator(mode="after")
    def _all_indexes(self) -> DumpPreviewParams:
        """``manage_indexes="all"`` (util_bbdd 3.3.0): solo con destino vaciado y ``on_error="raise"`` (W-04)."""
        if self.manage_indexes == "all" and (not self.truncate_target or self.on_error != "raise"):
            raise PydanticCustomError(
                "runs.dump_all_indexes",
                "Desactivar también los índices únicos exige vaciar el destino y fallar la tabla ante filas no "
                "admitidas.",
            )
        return self


class DumpApplyParams(BaseModel):
    """Volcado de datos con los parámetros de una vista previa correcta y reciente (ADR-009)."""

    preview_run: str = Field(pattern=RUN_ID_PATTERN, description="Vista previa dump_preview que se ejecuta.")
    confirm: str = Field(max_length=64, description="Alias de la conexión destino escrito a mano.")
    confirm_truncate: str | None = Field(
        default=None, max_length=16, description="«VACIAR» escrito a mano si la vista previa vacía el destino."
    )

    model_config = ConfigDict(extra="forbid")


class DumpRestoreParams(BaseModel):
    """Reactivar las constraints que un volcado interrumpido dejó desactivadas (G31, ADR-009 enmendado)."""

    dump_run: str = Field(pattern=RUN_ID_PATTERN, description="Volcado dump_apply con constraints sin restaurar.")
    confirm: str = Field(max_length=64, description="Alias de la conexión destino escrito a mano.")

    model_config = ConfigDict(extra="forbid")


#: Nombre de tabla (sin ``.``: el schema va aparte) y de columna (admite espacios, como en una cabecera de CSV).
TABLE_PATTERN = r"^[\w$#][\w$# -]{0,127}$"
COLUMN_PATTERN = r"^[^\x00-\x1f]{1,128}$"


class BulkPreviewParams(BaseModel):
    """Vista previa (modo seco) de una carga desde un fichero subido: valida, cuenta y genera el SQL (ADR-010)."""

    upload: str = Field(pattern=RUN_ID_PATTERN, description="Fichero subido al proyecto.")
    target_connection: str = _connection("Conexión destino.")
    target_schema: str | None = Field(
        default=None, pattern=OBJECT_NAME_PATTERN, description="Schema destino; vacío = el de la conexión."
    )
    table: str = Field(pattern=TABLE_PATTERN, description="Tabla destino.")
    operation: Literal["insert", "update", "delete"] = Field(description="Operación por fila del fichero.")
    mapping: dict[Annotated[str, Field(pattern=COLUMN_PATTERN)], Annotated[str, Field(pattern=COLUMN_PATTERN)]] = Field(
        default_factory=dict, max_length=500, description="Columna del fichero → columna de la tabla."
    )
    sheet: str | None = Field(default=None, max_length=100, description="Hoja del Excel; vacío = la primera.")
    delimiter: Literal[",", ";", "\t", "|"] | None = Field(default=None, description="Separador del CSV.")
    encoding: Literal["utf-8", "cp1252", "latin-1"] | None = Field(default=None, description="Codificación del CSV.")
    on_error: Literal["raise", "isolate"] = Field(default="raise", description="Filas que el destino no admite.")
    max_rejects: int | None = Field(default=None, ge=1, le=1_000_000, description="Rechazos máximos.")
    parallel: bool = Field(default=False, description="Plan paralelo automático (deja de ser atómico).")
    chunk_size: int | None = Field(default=None, ge=100, le=100_000, description="Filas por lote.")
    override_identity: bool = Field(
        default=False,
        description="Insert en PostgreSQL: conservar los valores del fichero en columnas GENERATED ALWAYS AS IDENTITY.",
    )
    exclude_autoincrement_pk: bool = Field(
        default=False, description="Insert: la BD asigna los ids (no se envían las columnas de PK autoincrementales)."
    )
    sync_pk_sequences: bool = Field(
        default=True, description="Insert: ajustar el contador de la PK (secuencia/IDENTITY/AUTO_INCREMENT) al máximo."
    )
    disable_indexes: bool = Field(
        default=False,
        description="Insert: desactivar los índices secundarios no únicos durante la carga y reconstruirlos al terminar "
        "(DDL en el destino; con «Paralelo», una vez antes de repartir los bloques entre los hilos).",
    )
    verify_counts: bool = Field(
        default=True,
        description="Contar las filas de la tabla destino (COUNT(*)) en la vista previa y antes y después de la carga "
        "para comprobar lo confirmado. En tablas muy grandes cuesta segundos por recuento: desactivarlo los evita.",
    )
    timezone_policy: Literal["naive", "utc"] = Field(
        default="naive",
        description="Fechas con zona horaria hacia columnas que no la guardan: naive, la hora local que trae el fichero; "
        "utc, convertida a UTC.",
    )

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _disable_indexes(self) -> BulkPreviewParams:
        """Índices desactivados (W-15.2, G71): solo en el insert. Desde util_bbdd 9.1.0 (W-06) también con el plan
        paralelo: ``bulk_insert_from_chunks(parallel=…)`` los desactiva una vez, antes de los hilos."""
        if self.disable_indexes and self.operation != "insert":
            raise PydanticCustomError("runs.bulk.disable_indexes_insert_only", "runs.bulk.disable_indexes_insert_only")
        return self


class BulkApplyParams(BaseModel):
    """Carga con los parámetros de una vista previa correcta y reciente (ADR-010)."""

    preview_run: str = Field(pattern=RUN_ID_PATTERN, description="Vista previa bulk_preview que se ejecuta.")
    confirm: str = Field(max_length=64, description="Alias de la conexión destino escrito a mano.")
    confirm_rows: int | None = Field(
        default=None, ge=0, description="Filas del destino afectadas (update/delete), escritas a mano."
    )
    accept_non_atomic: bool = Field(default=False, description="Acepta que la carga paralela no es atómica.")
    accept_index_ddl: bool = Field(
        default=False,
        description="Acepta el DDL de los índices en el destino (vista previa con disable_indexes): bloqueo de la tabla "
        "durante la carga y, en Oracle, índices UNUSABLE si la carga se corta.",
    )

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class OperationParam:
    """Parámetro de una operación tal como lo ve el formulario de lanzamiento."""

    name: str
    type: ParamType
    required: bool
    default: Any
    description: str
    minimum: float | None
    maximum: float | None
    options: list[str] | None = None
    group: str | None = None
    template_kind: str | None = None
    run_operation: str | None = None
    requires: str | None = None


#: Duración máxima de las operaciones que recorren todo un schema o escalan con el volumen (documentación, grafos,
#: comparación, volcado y carga bulk): 6 h (ADR-017; un grafo de 3 300 imágenes superaba la hora y un volcado o una
#: carga de millones de filas también).
LONG_JOB_TIMEOUT: Final = 6 * 3600


@dataclass(frozen=True)
class OperationSpec:
    """Operación lanzable."""

    name: str
    title: str
    description: str
    model: type[BaseModel]
    #: ``False``: no sale en el formulario genérico (se lanza desde otra pantalla) y no se puede relanzar.
    form: bool = True
    #: Duración máxima propia (segundos); ``None``: ``UBW_JOB_TIMEOUT_SECONDS``. ``UBW_JOB_TIMEOUT_OVERRIDES`` manda
    #: sobre ambos (ADR-017, ``limits.job_timeout``).
    timeout_seconds: int | None = None
    #: Avisa objeto a objeto: se detiene si pasa ``UBW_JOB_IDLE_TIMEOUT_SECONDS`` sin progreso (ADR-017).
    idle_timeout: bool = False

    @property
    def params(self) -> list[OperationParam]:
        schema = self.model.model_json_schema(by_alias=True)
        required = set(schema.get("required", []))
        result = []
        for name, prop in schema.get("properties", {}).items():
            raw_type = prop.get("type") or next(
                (p.get("type") for p in prop.get("anyOf", []) if p.get("type") != "null"), "string"
            )
            options = prop.get("enum")
            kind: ParamType
            if prop.get("ubw_kind") == "connection":
                kind = "connection"
            elif prop.get("ubw_kind") == "template":
                kind = "template"
            elif prop.get("ubw_kind") == "run":
                kind = "run"
            elif raw_type == "integer":
                kind = "integer"
            elif raw_type == "number":
                kind = "float"
            elif raw_type == "boolean":
                kind = "boolean"
            else:
                kind = "string"
            result.append(
                OperationParam(
                    name=name,
                    type=kind,
                    required=name in required,
                    default=prop.get("default"),
                    description=str(prop.get("description", "")),
                    minimum=prop.get("minimum"),
                    maximum=prop.get("maximum"),
                    options=[str(o) for o in options] if options else None,
                    group=prop.get("ubw_group"),
                    template_kind=prop.get("ubw_template_kind"),
                    run_operation=prop.get("ubw_run_operation"),
                    requires=prop.get("ubw_requires"),
                )
            )
        return result

    def connection_params(self, params: dict[str, Any]) -> list[str]:
        """Alias de conexión usados en ``params``."""
        names = {p.name for p in self.params if p.type == "connection"}
        return [str(params[name]) for name in names if params.get(name)]


OPERATIONS: dict[str, OperationSpec] = {
    "noop": OperationSpec(
        name="noop",
        title="Prueba del motor de ejecuciones",
        description="Simula una ejecución con pasos y artefactos de ejemplo (Markdown, HTML, SQL y SVG).",
        model=NoopParams,
    ),
    "documentation": OperationSpec(
        name="documentation",
        title="Documentación de la base de datos",
        description="Documenta un schema en Word, Excel, HTML y/o Markdown con util_bbdd (tablas, vistas, rutinas y "
        "diagramas).",
        model=DocumentationParams,
        timeout_seconds=LONG_JOB_TIMEOUT,
    ),
    "relationship_graph": OperationSpec(
        name="relationship_graph",
        title="Grafo de relaciones",
        description="Diagrama de las claves foráneas alrededor de una tabla (o de todas) con Graphviz.",
        model=RelationshipGraphParams,
        timeout_seconds=LONG_JOB_TIMEOUT,
        idle_timeout=True,
    ),
    "compare": OperationSpec(
        name="compare",
        title="Comparación de esquemas",
        description="Compara dos conexiones o schemas con util_bbdd: visor del diff e informes HTML, Excel, Word, "
        "Markdown y SQL.",
        model=CompareParams,
        timeout_seconds=LONG_JOB_TIMEOUT,
    ),
    "migrate_plan": OperationSpec(
        name="migrate_plan",
        title="Plan de migración DDL",
        description="Traduce el DDL de un schema a otro motor con util_bbdd: script, avisos y visor. No escribe en "
        "ninguna base de datos.",
        model=MigratePlanParams,
    ),
    "migrate_apply": OperationSpec(
        name="migrate_apply",
        title="Aplicar migración DDL",
        description="Modo seco o aplicación de un plan de migración en una conexión destino.",
        model=MigrateApplyParams,
        form=False,
    ),
    "migrate_undo": OperationSpec(
        name="migrate_undo",
        title="Borrar lo creado por una migración",
        description="Borra del destino las tablas, vistas y secuencias que creó una aplicación fallida o cancelada.",
        model=MigrateUndoParams,
        form=False,
    ),
    "dump_preview": OperationSpec(
        name="dump_preview",
        title="Volcado de datos: vista previa",
        description="Modo seco de un volcado de filas entre dos conexiones: orden de carga por FK, ciclos, filas y "
        "avisos por tabla. No escribe; desde su detalle se lanza el volcado.",
        model=DumpPreviewParams,
    ),
    "dump_apply": OperationSpec(
        name="dump_apply",
        title="Volcado de datos",
        description="Copia las filas según una vista previa correcta y reciente.",
        model=DumpApplyParams,
        form=False,
        timeout_seconds=LONG_JOB_TIMEOUT,
    ),
    "dump_restore": OperationSpec(
        name="dump_restore",
        title="Restaurar constraints",
        description="Reactiva las constraints que un volcado interrumpido dejó desactivadas en el destino.",
        model=DumpRestoreParams,
        form=False,
    ),
    "bulk_preview": OperationSpec(
        name="bulk_preview",
        title="Carga bulk: vista previa",
        description="Valida un fichero contra una tabla, cuenta las filas afectadas y genera el SQL sin ejecutarlo.",
        model=BulkPreviewParams,
        form=False,
    ),
    "bulk_apply": OperationSpec(
        name="bulk_apply",
        title="Carga bulk",
        description="Inserta, actualiza o borra filas desde un fichero según una vista previa correcta y reciente.",
        model=BulkApplyParams,
        form=False,
        timeout_seconds=LONG_JOB_TIMEOUT,
    ),
}


def get_operation(name: str) -> OperationSpec:
    """Operación por nombre.

    Raises:
        UnknownOperationError: No está en el catálogo.
    """
    spec = OPERATIONS.get(name)
    if spec is None:
        raise UnknownOperationError(Msg("runs.unknown_operation", name=name))
    return spec


def _param_msg(error: Any) -> Msg:
    """Error de Pydantic como :class:`Msg` (ADR-015): los validadores propios usan una clave del catálogo como
    ``type`` y los de Pydantic tienen ``validation.<type>``; sin traducción, el mensaje original de Pydantic."""
    kind = str(error.get("type", ""))
    ctx = {k: v if isinstance(v, str | int | float | bool) else str(v) for k, v in (error.get("ctx") or {}).items()}
    for key in (kind, f"validation.{kind}"):
        if has_key(key):
            return Msg(key, **ctx)
    return Msg("runs.param_error", text=str(error.get("msg", "")))


def validate_params(spec: OperationSpec, params: dict[str, Any]) -> dict[str, Any]:
    """Parámetros normalizados (con valores por defecto) o error por campo.

    Raises:
        RunParamsError: Con ``errors`` en el formato de FastAPI (``loc`` = ``["body", "params", campo]``).
    """
    try:
        model = spec.model.model_validate(params)
    except ValidationError as exc:
        errors: list[dict[str, Any]] = [
            field_error(["body", "params", *[str(p) for p in e["loc"]]], _param_msg(e), str(e["type"]))
            for e in exc.errors()
        ]
        first = errors[0]["msg"] if errors else None
        raise RunParamsError(first if isinstance(first, Msg) else None, errors=errors) from None
    return model.model_dump(mode="json", by_alias=True)
