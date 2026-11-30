"""Documentación y grafos de relaciones con util_bbdd (Fase 5); se ejecutan dentro del subproceso del job.

- ``DatabaseDocumentation(manager, directorio_salida, fichero_salida, imprimir, formatos, batch_window_seconds=0)``:
  siempre con ``fichero_salida`` explícito y sin ventana de agrupación (GAPS G2; desde util_bbdd 5.0.0 la ventana por
  defecto ya es 0, pero se sigue pasando). Su salida
  (``<dir>/<nombre>/{WORD,EXCEL,HTML,MARKDOWN}``) se recoloca en ``outputs/{word,excel,html,markdown}/`` del run; HTML
  y Markdown, como carpeta entera (``…/documentacion``).
- ``GraphvizRelationshipGraphExt``: grafo paginado de una tabla o de todas las que tienen relaciones.

El schema se pasa como argumento (``schema=``, util_bbdd 4.1.0; GAPS G22): en PostgreSQL, SQL Server y HSQLDB es el
schema; en MySQL/MariaDB, la base de datos; en Oracle, el owner (también otro que el usuario, si tiene permiso de
lectura; GAPS G21). En SQLite no aplica (solo existe ``main``).

Plantillas (ADR-011): van en ``imprimir["plantilla_word"]`` y ``imprimir["plantilla_excel"]`` (util_bbdd 4.1.0, G40 y
G41), que las valida al construir ``DatabaseDocumentation``. Si una falla, se genera de nuevo sin esa plantilla y la
ejecución termina con un aviso en lugar de un error.

Markdown (util_bbdd 5.3.0): bloque ``imprimir["markdown"]`` con Mermaid local (la web no sale a Internet,
ADR-007), mapa de trazabilidad (``trace_map``) y catálogo anterior (``previous``) opcionales. Desde util_bbdd 5.4.0
(G50) el Mermaid se **referencia** (``mermaid_js_ref``) sin copiarlo en cada ejecución: la web lo añade al ZIP. Sus diagramas son de
Mermaid: no necesitan Graphviz. Los errores de esos ficheros (``DocumentationConfigError``) nombran el fichero
interno (``inputs/…``; hasta util_bbdd 5.6.0, la ruta completa): ``markdown_input_error`` los convierte en un mensaje
con el nombre que ve el usuario y sin rutas. Desde util_bbdd 5.7.0 (G49) el mapa se valida también al subirlo
(``trace_map_error``, sin conectar).
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final, Literal

from docx.opc.exceptions import PackageNotFoundError

from app.i18n import LocalizedError, Msg
from app.integrations.util_bbdd.progress import RunProgress
from app.integrations.util_bbdd.table_filter import build_table_filter

logger = logging.getLogger(__name__)

Direction = Literal["both", "outgoing", "incoming"]
#: Columnas de los diagramas (documentación y grafo de relaciones). En la web ``compact`` es «sin columnas»; el
#: ``compact`` de util_bbdd (primero las de relación, luego el resto) es ``relations_first``.
GraphColumns = Literal["relations_first", "relations", "all", "compact"]
_GRAPH_COLUMN_MODE: Final[dict[str, str]] = {"relations_first": "compact", "relations": "relations", "all": "all"}

#: Procesos ``dot`` simultáneos por job (util_bbdd usa por defecto todos los núcleos hasta 8).
GRAPH_WORKERS: Final = 2
_FORMAT_DIRS: Final[dict[str, str]] = {"word": "WORD", "excel": "EXCEL", "html": "HTML", "markdown": "MARKDOWN"}
#: Formatos que se recolocan como carpeta entera (``outputs/<formato>/documentacion``) y su portada.
_SITE_FORMATS: Final[dict[str, str]] = {"html": "index.html", "markdown": "docs/index.md"}
#: Ruta del Mermaid que referencia el ``zensical.toml`` (relativa a ``docs/``) y artefacto que la web añade al ZIP (G50).
MERMAID_JS_REF: Final = "assets/javascripts/mermaid.min.js"
MARKDOWN_MERMAID_ARTIFACT: Final = f"outputs/markdown/documentacion/docs/{MERMAID_JS_REF}"
#: Formatos cuyos diagramas dibuja Graphviz (``dot``); los del Markdown son de Mermaid.
GRAPHVIZ_FORMATS: Final = frozenset({"word", "html"})
#: Longitud máxima del mensaje de un mapa o catálogo anterior inválido (los errores del mapa van todos juntos).
_MAX_MESSAGE: Final = 2000
#: Rutas absolutas (POSIX o Windows) que quedaran en un mensaje después de sustituir las conocidas. Solo cuentan si
#: empiezan al principio o tras un espacio, una comilla o un paréntesis: así no se tocan las rutas relativas
#: (``src/a/b.py``), las claves con ``/`` ni las URL (``https://…``, cuya barra sigue a ``:``).
_ABSOLUTE_PATH: Final = re.compile(r"""(?<![^\s'"(])(?:[A-Za-z]:)?[\\/](?:[^\s'"():;,\\/]+[\\/])+[^\s'"():;,\\/]*""")
#: Estilos que ``WordGenerator`` usa con nombre (``add_heading`` 0-3 y el DDL): si la plantilla no los tiene, python-docx
#: lanza ``KeyError`` en mitad del documento (GAPS G41).
WORD_REQUIRED_STYLES: Final = ("Title", "Heading 1", "Heading 2", "Heading 3", "No Spacing")


class GraphvizMissingError(LocalizedError, RuntimeError):
    """Graphviz (``dot``) no está instalado."""

    def __init__(self) -> None:
        super().__init__(Msg("integrations.graphviz_missing"))


class TableNotFoundError(LocalizedError, LookupError):
    """La tabla pedida para el grafo no existe en el schema."""


def graphviz_failed(exc: BaseException) -> bool:
    """Si ``exc`` viene de un ``dot`` que terminó con error (``graphviz.CalledProcessError``).

    util_bbdd solo captura ``OSError`` y ``RuntimeError`` por diagrama: el fallo de uno llega envuelto en el error del
    formato entero (``DocumentationRenderError``), con el de Graphviz en la cadena de causas (GAPS G39).
    """
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, subprocess.CalledProcessError):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


def target_schema(db_type: str, schema: str | None) -> str | None:
    """Schema que se pasa a util_bbdd: ``None`` si no se eligió o en SQLite (solo ``main``)."""
    if db_type == "sqlite" or not schema or not schema.strip():
        return None
    return schema.strip()


@dataclass(frozen=True)
class DocumentationOptions:
    """Opciones de la operación ``documentation`` (las del formulario, sin rutas del servidor)."""

    formats: tuple[str, ...]
    tables: bool = True
    table_columns: bool = True
    table_keys: bool = True
    table_indexes: bool = True
    table_ddl: bool = False
    views: bool = True
    view_ddl: bool = False
    routines: bool = False
    database_info: bool = True
    storage: bool = False
    engine_conditions: bool = False
    charset: bool = False
    graphs: bool = True
    graph_depth: int = 1
    graph_direction: Direction = "both"
    graph_columns: GraphColumns = "relations_first"
    graph_max_columns: int = 8
    graph_data_types: bool = False
    graph_orthogonal: bool = True
    #: Procesos ``dot`` simultáneos de los diagramas (``UBW_GRAPH_WORKERS``).
    graph_workers: int = GRAPH_WORKERS
    tables_per_document: int = 50
    html_items_per_page: int = 15
    markdown_site_name: str | None = None
    markdown_diagram_depth: int = 2
    #: Filtro de tablas y vistas (util_bbdd 5.5.0): patrones separados por comas, ya validados por los parámetros
    table_include: str | None = None
    table_exclude: str | None = None
    table_frontier: bool = True
    #: Idioma de los documentos (util_bbdd 5.10.0): ``es`` o ``en``
    locale: Literal["es", "en"] = "es"


@dataclass(frozen=True)
class MarkdownInputs:
    """Ficheros del Markdown: copias en la carpeta del run o ficheros del servidor (nunca rutas del usuario).

    ``trace_map`` (``.toml``/``.json``) y ``previous`` (``catalog.json`` de una documentación anterior) llevan el
    nombre que se muestra en los errores en lugar de su ruta.
    """

    mermaid_js: Path | None = None
    #: Mermaid referenciado sin copiar (util_bbdd 5.4.0, G50); excluyente con ``mermaid_js``.
    mermaid_js_ref: str | None = None
    trace_map: Path | None = None
    trace_map_name: str = "mapa de trazabilidad"
    previous: Path | None = None
    previous_name: str = "documentación anterior"


class MarkdownInputError(LocalizedError, ValueError):
    """Mapa de trazabilidad (``kind="trace_map"``) o documentación anterior (``kind="previous"``) no válidos.

    ``msg`` es el mensaje propio del ``code`` de util_bbdd (6.1.0, G58) con el nombre que ve el usuario; con un código
    que la web no conoce, el texto de util_bbdd sin rutas del servidor (``reason``).
    """

    def __init__(self, kind: Literal["trace_map", "previous"], msg: Msg) -> None:
        super().__init__(msg)
        self.kind = kind


#: Errores del contenido del mapa que se muestran (util_bbdd los da todos; el resto se resume en «y N más»).
_MAX_TRACE_ISSUES: Final = 10


def _code_of(exc: BaseException) -> str:
    return str(getattr(exc, "code", "") or "")


def _text_list(value: object) -> str:
    return ", ".join(str(item) for item in value) if isinstance(value, list | tuple) else str(value)


def _issues_msg(issues: object) -> Msg:
    """``params["errors"]`` de ``DOC_TRACE_MAP_INVALID`` como un :class:`Msg` (``«a; b; c»``) que se traduce entero."""
    items = [i for i in issues if isinstance(i, dict)] if isinstance(issues, list) else []
    parts: list[Msg] = []
    for issue in items[:_MAX_TRACE_ISSUES]:
        params = issue.get("params") or {}
        parts.append(
            Msg(
                f"integrations.doc.trace_issue.{issue.get('code')}",
                **{str(k): _text_list(v) for k, v in params.items()},
            )
        )
    if len(items) > _MAX_TRACE_ISSUES:
        parts.append(Msg("integrations.doc.trace_issue.more", count=len(items) - _MAX_TRACE_ISSUES))
    if not parts:
        return Msg("integrations.doc.trace_issue.unknown")
    joined = parts[-1]
    for part in reversed(parts[:-1]):
        joined = Msg("integrations.doc.join", first=part, rest=joined)
    return joined


#: Códigos de util_bbdd 6.1.0 con mensaje propio en la web: el nombre que ve el usuario va en ``name``.
_DOC_INPUT_CODES: Final = frozenset(
    {
        "DOC_TRACE_MAP_EXTENSION",
        "DOC_TRACE_MAP_TOO_LARGE",
        "DOC_TRACE_MAP_UNREADABLE",
        "DOC_TRACE_MAP_INVALID",
        "DOC_PREVIOUS_NOT_FOUND",
        "DOC_PREVIOUS_TOO_LARGE",
        "DOC_PREVIOUS_UNREADABLE",
        "DOC_PREVIOUS_NOT_A_CATALOG",
        "DOC_PREVIOUS_VERSION_UNSUPPORTED",
        "DOC_PREVIOUS_ENGINE_MISMATCH",
    }
)


def doc_input_msg(exc: BaseException, kind: Literal["trace_map", "previous"], inputs: MarkdownInputs) -> Msg:
    """Mensaje de un ``DocumentationConfigError`` del mapa o de la documentación anterior, en el idioma de la web.

    Se compone con el ``code`` y los ``params`` de util_bbdd (6.1.0, G58), nunca con su texto en español; el fichero
    se nombra como lo ve el usuario. Con un código desconocido (otra versión de util_bbdd), el texto sin rutas.
    """
    code = _code_of(exc)
    params: dict[str, object] = dict(getattr(exc, "params", None) or {})
    name = inputs.trace_map_name if kind == "trace_map" else inputs.previous_name
    if code not in _DOC_INPUT_CODES:
        return Msg(f"integrations.doc.invalid_{kind}", reason=public_message(str(exc), inputs))
    values: dict[str, object] = {"name": name}
    for key in ("max_bytes", "error", "found", "supported", "previous", "current"):
        if key in params:
            values[key] = str(params[key])
    if code == "DOC_TRACE_MAP_INVALID":
        values["issues"] = _issues_msg(params.get("errors"))
    return Msg(f"integrations.doc.code.{code}", **values)


def markdown_input_error(exc: BaseException, inputs: MarkdownInputs) -> MarkdownInputError | None:
    """``DocumentationConfigError`` de ``markdown.trace_map`` o ``markdown.previous`` en la cadena de ``exc``, con las
    rutas del servidor sustituidas por los nombres que se muestran; ``None`` si el fallo es otro."""
    from util_bbdd.exceptions import DocumentationConfigError

    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, DocumentationConfigError):
            code = _code_of(current)
            # util_bbdd 6.1.0 (G58): el código dice de qué fichero es; antes, el texto («markdown.trace_map …»)
            if code.startswith("DOC_TRACE_MAP_") or (
                not code.startswith("DOC_") and "markdown.trace_map" in str(current)
            ):
                return MarkdownInputError(kind="trace_map", msg=doc_input_msg(current, "trace_map", inputs))
            if code.startswith("DOC_PREVIOUS_") or (
                not code.startswith("DOC_") and "markdown.previous" in str(current)
            ):
                return MarkdownInputError(kind="previous", msg=doc_input_msg(current, "previous", inputs))
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return None


def trace_map_error(path: Path, shown_name: str) -> Msg | None:
    """Valida un mapa de trazabilidad sin conectar (``validate_trace_map``, util_bbdd 5.7.0, G49).

    Args:
        path: Fichero ya guardado (``.toml`` o ``.json``: util_bbdd elige el formato por la extensión).
        shown_name: Nombre que subió el usuario; sustituye al del fichero en el mensaje.

    Returns:
        ``None`` si es válido; si no, el mensaje con todos los errores (texto de util_bbdd, con ``shown_name`` y sin
        rutas, como parámetro ``reason``).
    """
    from util_bbdd.doc import validate_trace_map
    from util_bbdd.exceptions import DocumentationConfigError

    try:
        validate_trace_map(path)
    except DocumentationConfigError as exc:
        return doc_input_msg(exc, "trace_map", MarkdownInputs(trace_map=path, trace_map_name=shown_name))
    return None


def public_message(message: str, inputs: MarkdownInputs) -> str:
    """Mensaje sin rutas del servidor: cada fichero conocido por su nombre y cualquier otra ruta absoluta, fuera."""
    for path, label in ((inputs.trace_map, inputs.trace_map_name), (inputs.previous, inputs.previous_name)):
        if path is not None:
            for variant in sorted({str(path), path.as_posix()}, key=len, reverse=True):
                message = message.replace(variant, label)
            message = message.replace(f"({path.name})", f"({label})").replace(f": {path.name}", f": {label}")
    message = _ABSOLUTE_PATH.sub("<fichero>", message)
    message = message.replace("markdown.trace_map", "El mapa de trazabilidad").replace(
        "markdown.previous", "La documentación anterior"
    )
    return message if len(message) <= _MAX_MESSAGE else message[: _MAX_MESSAGE - 1] + "…"


@dataclass(frozen=True)
class DocumentTemplates:
    """Plantillas de una documentación: copias en la carpeta del run (nunca rutas que elija el usuario)."""

    word: Path | None = None
    word_table_style: str | None = None
    excel: Path | None = None
    excel_table_style: str | None = None


@dataclass
class _Outcome:
    warnings: list[str] = field(default_factory=list)
    applied: dict[str, bool] = field(default_factory=dict)
    by_format: dict[str, list[str]] = field(default_factory=dict)


def word_template_failed(exc: BaseException) -> bool:
    """Si ``exc`` viene de la plantilla Word: estilo ausente (G41), fichero que no es un Word o plantilla no encontrada.

    Los fallos de Graphviz no cuentan: generar sin plantilla no los arregla.
    """
    from util_bbdd.exceptions import DocumentationConfigError

    if graphviz_failed(exc):
        return False
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        message = str(current)
        if (
            (isinstance(current, KeyError) and "style" in message)
            or isinstance(current, zipfile.BadZipFile)
            or isinstance(current, PackageNotFoundError)
            or (isinstance(current, ValueError) and "not a Word file" in message)
            # util_bbdd 6.1.0 (G58): plantilla que no existe, no es un Word o le faltan estilos
            or (isinstance(current, DocumentationConfigError) and _code_of(current).startswith("DOC_WORD_TEMPLATE_"))
        ):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


def excel_template_failed(exc: BaseException) -> bool:
    """Si ``exc`` viene de la plantilla Excel: no existe, no es un libro, sin hojas o con un tema que referencia otros
    ficheros (``DocumentationConfigError`` con ``code`` ``DOC_EXCEL_TEMPLATE_*``, util_bbdd 6.1.0)."""
    from util_bbdd.exceptions import DocumentationConfigError

    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, DocumentationConfigError) and _code_of(current).startswith("DOC_EXCEL_TEMPLATE_"):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


def build_imprimir(
    options: DocumentationOptions,
    *,
    word_template: Path | None = None,
    table_style: str | None = None,
    excel_template: Path | None = None,
    excel_table_style: str | None = None,
    markdown: MarkdownInputs | None = None,
) -> dict[str, Any]:
    """Configuración ``imprimir`` de ``DatabaseDocumentation`` (``PrintConfigManager``).

    Las plantillas son copias en la carpeta del run; ``table_style`` es el estilo de tabla de Word y
    ``excel_table_style``, el del Excel (``table_style_excel``, util_bbdd 4.1.0). El bloque ``markdown`` (util_bbdd
    5.3.0) solo va si se pide ese formato: el resto de formatos no cambia.
    """
    extra: dict[str, Any] = {}
    if word_template is not None:
        extra["plantilla_word"] = str(word_template)
        if table_style:
            extra["table_style"] = table_style
    if excel_template is not None:
        extra["plantilla_excel"] = str(excel_template)
        if excel_table_style:
            extra["table_style_excel"] = excel_table_style
    return {
        **extra,
        "tablas": {
            "imprimir_tablas": options.tables,
            "columnas": options.tables and options.table_columns,
            "pk": options.tables and options.table_keys,
            "fk": options.tables and options.table_keys,
            "unicas": options.tables and options.table_keys,
            "indices": options.tables and options.table_indexes,
            "ddl": options.tables and options.table_ddl,
            "charset_collation": options.tables and options.charset,
        },
        "vistas": {
            "imprimir_vistas": options.views,
            "columnas": options.views,
            "ddl": options.views and options.view_ddl,
        },
        "rutinas": {"imprimir_procedures": options.routines, "imprimir_function": options.routines},
        "almacenamiento": {"imprimir_almacenamiento": options.storage},
        "condiciones_motor": {"imprimir_condiciones_motor": options.engine_conditions},
        "info_database": {
            "imprimir_info_database": options.database_info,
            "version": options.database_info,
            "charset_collation": options.database_info and options.charset,
        },
        "columnas_charset": {"charset_collation": options.charset},
        "grafo": {
            "enabled": options.graphs,
            "max_depth": options.graph_depth,
            "direction": options.graph_direction,
            "workers": options.graph_workers,
            "show_columns": options.graph_columns != "compact",
            "orthogonal_edges": options.graph_orthogonal,  # util_bbdd 4.1.0 (G39)
            "columns": {
                "mode": _GRAPH_COLUMN_MODE.get(options.graph_columns, "relations"),
                "max_items": options.graph_max_columns,
                "show_data_types": options.graph_data_types,
            },
        },
        "tablas_por_documento": options.tables_per_document,
        "html_items_por_pagina": options.html_items_per_page,
        **({"markdown": _markdown_block(options, markdown)} if "markdown" in options.formats else {}),
        **({"filtro": _filter_block(options)} if options.table_include or options.table_exclude else {}),
    }


def _patterns(value: str | None) -> list[str]:
    """Patrones separados por comas, sin vacíos."""
    return [part.strip() for part in (value or "").split(",") if part.strip()]


def _filter_block(options: DocumentationOptions) -> dict[str, Any]:
    """``imprimir["filtro"]`` (util_bbdd 5.5.0): tablas y vistas por patrones, en todos los formatos."""
    return {
        "incluir": _patterns(options.table_include),
        "excluir": _patterns(options.table_exclude),
        "frontera": options.table_frontier,
    }


def _markdown_block(options: DocumentationOptions, inputs: MarkdownInputs | None) -> dict[str, Any]:
    """``imprimir["markdown"]``: tope de profundidad, título y ficheros (el resto, los valores de util_bbdd)."""
    chosen = inputs or MarkdownInputs()
    block: dict[str, Any] = {"max_diagram_depth": options.markdown_diagram_depth}
    if options.markdown_site_name:
        block["site_name"] = options.markdown_site_name
    if chosen.mermaid_js_ref is not None:
        block["mermaid_js_ref"] = chosen.mermaid_js_ref
    files = (("mermaid_js", chosen.mermaid_js), ("trace_map", chosen.trace_map), ("previous", chosen.previous))
    for key, path in files:
        if path is not None:
            block[key] = str(path)
    return block


def _move(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.rmtree(target) if target.is_dir() else target.unlink()
    shutil.move(str(source), str(target))


def generate_documentation(
    db_type: str,
    conn_params: dict[str, Any],
    *,
    schema: str | None,
    options: DocumentationOptions,
    outputs_dir: Path,
    work_dir: Path,
    name: str,
    templates: DocumentTemplates | None = None,
    markdown: MarkdownInputs | None = None,
    progress: RunProgress | None = None,
) -> dict[str, Any]:
    """Genera la documentación y la deja en ``outputs_dir/{word,excel,html/documentacion,markdown/documentacion}``.

    Con ``progress`` (GAPS G1, util_bbdd 4.1.0) el run muestra el avance por formato y tabla y se puede cancelar entre
    tablas (``OperationCancelledError``).

    Returns:
        ``{"tables", "views", "routines", "formats": {formato: ruta relativa a outputs_dir}, "warnings": [...],
        "warnings_by_format": {"word"|"excel": [...]}, "templates_applied": {"word"|"excel": bool}}`` (solo los
        formatos con plantilla).

    Raises:
        GraphvizMissingError (solo si hay diagramas de Word o HTML), MarkdownInputError (mapa de trazabilidad o
        documentación anterior no válidos, con un mensaje sin rutas) y las excepciones de util_bbdd.
    """
    if options.graphs and GRAPHVIZ_FORMATS & set(options.formats) and shutil.which("dot") is None:
        raise GraphvizMissingError()
    chosen = templates or DocumentTemplates()
    outcome = _Outcome()
    try:
        summary = _document_with_template(
            conn_params,
            db_type,
            options,
            outputs_dir,
            work_dir,
            name,
            chosen,
            outcome,
            target_schema(db_type, schema),
            progress,
            markdown,
        )
    except Exception as exc:  # frontera de util_bbdd: los errores del mapa o del anterior, sin rutas
        error = markdown_input_error(exc, markdown or MarkdownInputs())
        if error is None:
            raise
        raise error from None
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    return {
        **summary,
        "warnings": outcome.warnings,
        "warnings_by_format": outcome.by_format,
        "templates_applied": outcome.applied,
    }


def _document_with_template(
    params: dict[str, Any],
    db_type: str,
    options: DocumentationOptions,
    outputs_dir: Path,
    work_dir: Path,
    name: str,
    templates: DocumentTemplates,
    outcome: _Outcome,
    schema: str | None,
    progress: RunProgress | None = None,
    markdown: MarkdownInputs | None = None,
) -> dict[str, Any]:
    """Documenta con las plantillas; si falla por una (G40, G41), se repite sin ella (como mucho, sin las dos)."""
    word = templates.word if "word" in options.formats else None
    excel = templates.excel if "excel" in options.formats else None
    while True:
        imprimir = build_imprimir(
            options,
            word_template=word,
            table_style=templates.word_table_style,
            excel_template=excel,
            excel_table_style=templates.excel_table_style,
            markdown=markdown,
        )
        try:
            summary = _document(params, db_type, options, outputs_dir, work_dir, name, imprimir, schema, progress)
        except Exception as exc:  # frontera de util_bbdd: solo se reintenta si el fallo es de una plantilla
            if word is not None and word_template_failed(exc):
                word = None
                _fallback(outcome, "word", exc)
            elif excel is not None and excel_template_failed(exc):
                excel = None
                _fallback(outcome, "excel", exc)
            else:
                raise
            shutil.rmtree(work_dir, ignore_errors=True)
            continue
        if word is not None:
            outcome.applied["word"] = True
        if excel is not None:
            outcome.applied["excel"] = True
        return summary


def _fallback(outcome: _Outcome, kind: Literal["word", "excel"], exc: BaseException) -> None:
    label = "Word" if kind == "word" else "Excel"
    logger.warning(f"Plantilla {label} no aplicada", extra={"template_fallback": kind, "exc_type": type(exc).__name__})
    outcome.applied[kind] = False
    target = "el documento Word" if kind == "word" else "el libro Excel"
    message = f"La plantilla {label} no se pudo aplicar: {target} usa el formato por defecto."
    outcome.warnings.append(message)
    outcome.by_format.setdefault(kind, []).append(message)


def _document(
    params: dict[str, Any],
    db_type: str,
    options: DocumentationOptions,
    outputs_dir: Path,
    work_dir: Path,
    name: str,
    imprimir: dict[str, Any],
    schema: str | None,
    progress: RunProgress | None = None,
) -> dict[str, Any]:
    from util_bbdd import SyncDatabaseManager
    from util_bbdd.doc import DatabaseDocumentation

    with SyncDatabaseManager(db_type, params, use_pool=False) as manager:
        result = DatabaseDocumentation(
            manager,
            directorio_salida=work_dir,
            fichero_salida=Path(name),
            imprimir=imprimir,
            formatos=list(options.formats),
            batch_window_seconds=0,
            schema=schema,
            on_progress=progress,
            cancel_token=progress.token if progress is not None else None,
            locale=options.locale,
        ).generate()
    produced: dict[str, str] = {}
    base = work_dir / name
    for fmt in options.formats:
        folder = base / _FORMAT_DIRS[fmt]
        if not folder.exists():
            continue
        if fmt in _SITE_FORMATS:  # carpeta entera: el Markdown tiene docs/, zensical.toml y manifest.json
            target = outputs_dir / fmt / "documentacion"
            _move(folder, target)
            produced[fmt] = (target / _SITE_FORMATS[fmt]).relative_to(outputs_dir).as_posix()
        else:
            files = sorted(p for p in folder.iterdir() if p.is_file())
            for file in files:
                _move(file, outputs_dir / fmt / file.name)
            if files:
                produced[fmt] = (outputs_dir / fmt / files[0].name).relative_to(outputs_dir).as_posix()
    return {
        "tables": result.tables,
        "views": result.views,
        "routines": result.routines,
        "formats": produced,
        # util_bbdd 5.5.0: tablas de la frontera del filtro (vacío sin filtro)
        "frontier": list(result.frontier),
    }


@dataclass(frozen=True)
class GraphOptions:
    """Opciones de la operación ``relationship_graph``."""

    table: str | None = None
    max_depth: int = 1
    direction: Direction = "both"
    column_mode: GraphColumns = "relations"
    max_columns: int = 8
    show_data_types: bool = False
    orthogonal_edges: bool = True
    max_subnodes: int = 10
    format: Literal["svg", "png"] = "svg"
    #: Patrones de las tablas con grafo, sin tabla central (util_bbdd 6.0.0, G60).
    table_include: str | None = None
    table_exclude: str | None = None
    #: Procesos ``dot`` simultáneos (``UBW_GRAPH_WORKERS``); util_bbdd 6.0.0 los usa en el grafo de todas (G61).
    workers: int = GRAPH_WORKERS


def generate_graphs(
    db_type: str,
    conn_params: dict[str, Any],
    *,
    schema: str | None,
    options: GraphOptions,
    output_dir: Path,
    progress: RunProgress | None = None,
) -> dict[str, Any]:
    """Grafo de ``options.table`` (paginado si hay muchas relaciones) o de todas las tablas con relaciones.

    Sin tabla, ``options.table_include``/``table_exclude`` eligen las tablas con grafo (util_bbdd 6.0.0); sin ninguna
    coincidencia, util_bbdd lanza ``InvalidArgumentError`` (``TABLE_FILTER_NO_MATCH``).

    Con ``progress`` (GAPS G1, util_bbdd 4.1.0), el grafo de todas las tablas avisa tabla a tabla y se puede cancelar
    entre tablas (``OperationCancelledError``); el de una tabla es una sola unidad.

    Returns:
        ``{"files": [nombres], "tables": n, "errors": n}``.

    Raises:
        GraphvizMissingError, LookupError (tabla inexistente) y las de util_bbdd.
    """
    from util_bbdd import SyncDatabaseManager
    from util_bbdd.analysis.graphviz_ext import GraphvizRelationshipGraphExt

    if shutil.which("dot") is None:
        raise GraphvizMissingError()
    graph_schema = target_schema(db_type, schema)
    output_dir.mkdir(parents=True, exist_ok=True)
    with SyncDatabaseManager(db_type, conn_params, use_pool=False) as manager:
        graph = GraphvizRelationshipGraphExt(
            manager,
            show_columns=options.column_mode != "compact",
            column_mode=_GRAPH_COLUMN_MODE.get(options.column_mode, "relations"),
            max_columns=options.max_columns,
            show_data_types=options.show_data_types,
            orthogonal_edges=options.orthogonal_edges,
            max_depth=options.max_depth,
            direction=options.direction,
            render_workers=options.workers,
            schema=graph_schema,
        )
        if options.table:
            tables = {t.name for t in manager.get_schema_metadata(graph_schema, kinds={_tables_kind()}).tables()}
            if options.table not in tables:
                raise TableNotFoundError(Msg("integrations.doc.table_not_found", table=options.table))
            files = graph.generate_graphviz_graph_paginated_ext(
                table_name=options.table,
                output_dir=output_dir,
                format=options.format,
                max_subnodes=options.max_subnodes,
            )
            return {"files": [p.name for p in files], "tables": 1, "errors": 0}
        results = graph.generate_all_tables_graphs_ext(
            output_dir=output_dir,
            format=options.format,
            max_subnodes=options.max_subnodes,
            on_progress=progress,
            cancel_token=progress.token if progress is not None else None,
            table_filter=build_table_filter(options.table_include, options.table_exclude),
        )
    names = [Path(f).name for r in results.values() for f in r.get("files", [])]
    errors = sum(1 for r in results.values() if r.get("status") == "error")
    return {"files": names, "tables": len(results), "errors": errors}


def _tables_kind() -> Any:
    from util_bbdd.metadata import Kind

    return Kind.TABLES
