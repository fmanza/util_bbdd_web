"""``documentation`` y ``relationship_graph``: documentación y grafos de util_bbdd como ejecuciones (Fase 5).

Plantillas (ADR-011): se copian a ``inputs/`` tras comprobar su SHA-256 (la ejecución no depende de que sigan
existiendo); si no están o no se pueden aplicar, la documentación sale con el formato por defecto y un aviso.

Markdown (util_bbdd 5.3.0): el mapa de trazabilidad (una plantilla ``trace``) y el ``catalog.json`` de la documentación
anterior también se copian a ``inputs/``; a diferencia de las plantillas de Office, si faltan o no son válidos la
ejecución falla (``invalid_trace_map``, ``invalid_previous``): una trazabilidad o unos cambios ausentes en silencio
serían peores que un error. ``mermaid.min.js`` es el de ``UBW_MERMAID_JS``: la web no sale a Internet (ADR-007).
Desde util_bbdd 5.4.0 (G50) no se copia en cada ejecución: ``zensical.toml`` (``mkdocs.yml`` antes de 5.6.0) lo
referencia (``mermaid_js_ref``) y el ZIP lo añade al descargar; ``run.json`` lo anota en ``markdown_mermaid``.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Any, Final

from app.db.models import Project
from app.db.session import new_session
from app.domain.runs.documentations import previous_catalog
from app.domain.runs.errors import RunParamsError
from app.domain.runs.operations import DocumentationParams, RelationshipGraphParams
from app.domain.templates.errors import TemplateNotFoundError
from app.domain.templates.files import Kind, display_name
from app.domain.templates.service import resolve_for_run, template_file
from app.i18n import LocalizedError, Msg
from app.integrations.util_bbdd.documentation import (
    MARKDOWN_MERMAID_ARTIFACT,
    MERMAID_JS_REF,
    DocumentationOptions,
    DocumentTemplates,
    GraphOptions,
    GraphvizMissingError,
    MarkdownInputError,
    MarkdownInputs,
    generate_documentation,
    generate_graphs,
    graphviz_failed,
)
from app.integrations.util_bbdd.isolated import classify
from app.integrations.util_bbdd.progress import RunProgress, is_cancellation
from app.jobs.context import JobContext, JobError
from app.workspace.layout import TEMPLATES_INPUT, write_json_atomic

#: Mensaje de cada código de ``classify`` (los demás: ``jobs.library_failed`` con el tipo de la excepción).
_MESSAGES: Final[dict[str, str]] = {
    "connection_failed": "jobs.connection_failed",
    "driver_missing": "jobs.driver_missing",
    "oracle_client_failed": "jobs.oracle_client_failed",
    "timeout": "jobs.timeout_db",
    "invalid_config": "jobs.invalid_config",
}


def msg_list(parts: list[Msg]) -> Msg:
    """Une de uno a tres mensajes con «; » (cada parte se traduce por separado)."""
    names = ("a", "b", "c")
    return Msg(f"jobs.list.{len(parts)}", **dict(zip(names, parts, strict=False)))


def library_msg(code: str, exc: BaseException) -> Msg:
    """Mensaje propio de un fallo de util_bbdd o del driver por su código (nunca el texto del driver)."""
    key = _MESSAGES.get(code)
    return Msg(key) if key else Msg("jobs.library_failed", exc_type=type(exc).__name__)


def _job_error(exc: Exception) -> JobError:
    """Error saneado: código estable y mensaje propio (nunca el texto del driver)."""
    if isinstance(exc, JobError):
        return exc
    if is_cancellation(exc):
        return JobError("cancelled", Msg("jobs.cancelled_by_user"))
    if isinstance(exc, GraphvizMissingError):
        return JobError("graphviz_missing", exc.msg)
    if isinstance(exc, MarkdownInputError):  # mensaje ya sin rutas del servidor
        return JobError(f"invalid_{exc.kind}", exc.msg)
    if isinstance(exc, LocalizedError) and isinstance(exc, LookupError):  # tabla o schema inexistentes
        return JobError("invalid_params", exc.msg)
    if graphviz_failed(exc):
        return JobError("graphviz_failed", Msg("jobs.doc.graphviz_failed"))
    if getattr(exc, "code", None) == "TABLE_FILTER_NO_MATCH":  # util_bbdd 6.0.0: código estable (G58)
        return JobError("invalid_params", Msg("jobs.graph.no_matching_tables"))
    code = classify(exc)
    return JobError(code, library_msg(code, exc))


#: Avisos por formato (``word``, ``excel``, ``markdown``): cada tarjeta de salida muestra los suyos.
Warnings = dict[str, list[str]]

_LABELS = {"word": ("Word", "el documento Word"), "excel": ("Excel", "el libro Excel")}
#: Fases de util_bbdd en el mensaje de progreso del run.
_PHASES = {"metadata": "Leyendo el catálogo", "word": "Word", "excel": "Excel", "html": "HTML", "markdown": "Markdown"}
_FORMATS = ("word", "excel", "html", "markdown")


def _copy_template(ctx: JobContext, project: Project | None, template_id: str, kind: Kind) -> tuple[Any, Path] | None:
    """Plantilla del proyecto o global copiada en ``inputs/`` (``None`` si ya no está o su contenido cambió)."""
    with new_session() as db:
        template = resolve_for_run(db, project, template_id, kind) if project is not None else None
        if template is None:
            return None
        db.expunge(template)
    try:
        data = template_file(template, ctx.settings).read_bytes()
    except TemplateNotFoundError, OSError, ValueError:
        return None
    if hashlib.sha256(data).hexdigest() != template.sha256:
        return None
    target = ctx.run_dir / "inputs" / f"plantilla_{kind}{Path(template.path).suffix}"  # util_bbdd usa la extensión
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return template, target


def _templates(
    ctx: JobContext, params: DocumentationParams
) -> tuple[DocumentTemplates, list[dict[str, Any]], Warnings]:
    """Plantillas elegidas (copias en ``inputs/``), su registro para ``run.json`` y los avisos de las que faltan."""
    chosen: dict[Kind, str | None] = {"word": params.word_template, "excel": params.excel_template}
    paths: dict[str, Any] = {}
    entries: list[dict[str, Any]] = []
    warnings: Warnings = {}
    if not any(chosen.values()):
        return DocumentTemplates(), entries, warnings
    with new_session() as db:
        project = db.get(Project, ctx.project_id)
        if project is not None:
            db.expunge(project)
    for kind, template_id in chosen.items():
        if not template_id:
            continue
        found = _copy_template(ctx, project, template_id, kind)
        if found is None:
            label, output = _LABELS[kind]
            warnings.setdefault(kind, []).append(
                f"La plantilla {label} ya no está disponible: {output} usa el formato por defecto."
            )
            entries.append({"kind": kind, "id": template_id, "applied": False})
            continue
        template, path = found
        paths[kind], paths[f"{kind}_table_style"] = path, template.table_style
        entries.append({
            "kind": kind, "id": template.id, "scope": "global" if template.project_id is None else "project",
            "name": template.name, "sha256": template.sha256,
        })  # fmt: skip
    return DocumentTemplates(**paths), entries, warnings


def _record(
    ctx: JobContext, entries: list[dict[str, Any]], warnings: Warnings, mermaid: dict[str, str] | None = None
) -> None:
    """``inputs/templates.json``: lo recoge ``run.json`` al cerrar el run (avisos en lista y por formato y, con el
    Mermaid referenciado, ``markdown_mermaid``)."""
    flat = [message for kind in _FORMATS for message in warnings.get(kind, [])]
    if entries or flat or mermaid:
        data: dict[str, Any] = {
            "templates": entries,
            "warnings": flat,
            "warnings_by_format": {k: v for k, v in warnings.items() if v},
        }
        if mermaid:
            data["markdown_mermaid"] = mermaid
        write_json_atomic(ctx.run_dir / TEMPLATES_INPUT, data)


def _mermaid_js(ctx: JobContext, warnings: Warnings) -> Path | None:
    """``UBW_MERMAID_JS`` si existe (se referencia, no se copia: G50); si no, el ``zensical.toml`` carga Mermaid de
    Internet y se avisa."""
    path = ctx.settings.mermaid_js
    if path is not None and path.is_file():
        return path
    ctx.logger.warning("UBW_MERMAID_JS no existe: el sitio Markdown cargará Mermaid de Internet")
    warnings.setdefault("markdown", []).append(
        "Mermaid no está instalado en el servidor: el sitio Markdown cargará los diagramas de Internet."
    )
    return None


def _trace_map(ctx: JobContext, params: DocumentationParams, entries: list[dict[str, Any]]) -> tuple[Path, str] | None:
    """Mapa de trazabilidad elegido, copiado en ``inputs/``, y su nombre visible; lo anota en ``entries`` (``run.json``).

    Raises:
        JobError: ``invalid_trace_map`` si ya no está o su contenido cambió.
    """
    if not params.trace_map:
        return None
    with new_session() as db:
        project = db.get(Project, ctx.project_id)
        if project is not None:
            db.expunge(project)
    found = _copy_template(ctx, project, params.trace_map, "trace")
    if found is None:
        entries.append({"kind": "trace", "id": params.trace_map, "applied": False})
        raise JobError("invalid_trace_map", Msg("jobs.doc.trace_map_gone"))
    template, path = found
    entries.append({
        "kind": "trace", "id": template.id, "scope": "global" if template.project_id is None else "project",
        "name": template.name, "sha256": template.sha256,
    })  # fmt: skip
    return path, display_name(template.filename)


def _previous(ctx: JobContext, params: DocumentationParams) -> Path | None:
    """``catalog.json`` de la documentación anterior copiado en ``inputs/previous/`` (se comprueba otra vez aquí).

    Raises:
        JobError: ``invalid_previous`` si ya no es válida (purgada entre el encolado y el inicio, p. ej.).
    """
    if not params.markdown_previous_run:
        return None
    with new_session() as db:
        project = db.get(Project, ctx.project_id)
        try:
            source = previous_catalog(db, project, ctx.params, ctx.settings) if project is not None else None
        except RunParamsError as exc:
            raise JobError("invalid_previous", exc.detail or Msg("jobs.doc.previous_invalid")) from None
    if source is None:
        raise JobError("invalid_previous", Msg("jobs.doc.previous_missing"))
    target = ctx.run_dir / "inputs" / "previous" / "catalog.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return target


def _markdown_inputs(
    ctx: JobContext, params: DocumentationParams, entries: list[dict[str, Any]], warnings: Warnings
) -> MarkdownInputs | None:
    if not params.markdown:
        return None
    trace = _trace_map(ctx, params, entries)
    mermaid = _mermaid_js(ctx, warnings)
    return MarkdownInputs(
        mermaid_js_ref=MERMAID_JS_REF if mermaid is not None else None,
        trace_map=trace[0] if trace else None,
        trace_map_name=f"«{trace[1]}»" if trace else "mapa de trazabilidad",
        previous=_previous(ctx, params),
    )


def run_documentation(ctx: JobContext) -> None:
    params = DocumentationParams.model_validate(ctx.params)
    ctx.progress("connecting", f"Preparando la conexión «{params.connection}»")
    db_type, conn_params = ctx.connection_params(params.connection)
    formats = tuple(f for f in _FORMATS if getattr(params, f))
    options = DocumentationOptions(
        formats=formats,
        **params.model_dump(include=set(DocumentationOptions.__dataclass_fields__) - {"formats"}),
        graph_workers=ctx.settings.graph_workers,  # administrable (ADR-018)
    )
    templates, entries, warnings = _templates(ctx, params)
    try:
        markdown = _markdown_inputs(ctx, params, entries, warnings)
    except JobError:
        _record(ctx, entries, warnings)
        raise
    ctx.progress("running", f"Generando documentación ({', '.join(formats)})")
    try:
        summary = generate_documentation(
            db_type,
            conn_params,
            schema=params.schema_name,
            options=options,
            outputs_dir=ctx.run_dir / "outputs",
            work_dir=ctx.run_dir / "work",
            name="documentacion",
            templates=templates,
            markdown=markdown,
            progress=RunProgress(
                lambda message, pct: ctx.progress("running", message, pct),
                ctx.cancel_requested,
                ("metadata", *formats),
                _PHASES,
            ),
        )
    except Exception as exc:  # frontera de util_bbdd: el log solo lleva el tipo
        _record(ctx, entries, warnings)
        if is_cancellation(exc):
            ctx.logger.info("Documentación cancelada entre tablas")
            raise _job_error(exc) from None
        ctx.logger.error("Documentación fallida", extra={"exc_type": type(exc).__name__})
        raise _job_error(exc) from None
    applied: dict[str, bool] = summary.pop("templates_applied")
    applied["trace"] = markdown is not None and markdown.trace_map is not None  # si no valía, ya habría fallado
    for entry in entries:
        entry.setdefault("applied", applied.get(entry["kind"], False))
    summary.pop("warnings")  # los mismos que ``warnings_by_format``, ya agrupados
    for kind, messages in summary.pop("warnings_by_format").items():
        warnings.setdefault(kind, []).extend(messages)
    _record(ctx, entries, warnings, _mermaid_record(ctx, markdown))
    # Frontera del filtro (util_bbdd 5.5.0): en el mensaje final; en el log, solo cuántas (son nombres de la BD)
    frontier: list[str] = summary.pop("frontier", [])
    count = sum(len(messages) for messages in warnings.values())
    ctx.logger.info("Documentación generada", extra={**summary, "frontier": len(frontier), "warnings": count})
    notice = " (con avisos)" if count else ""
    ctx.progress(
        "reporting",
        f"{summary['tables']} tablas, {summary['views']} vistas y {summary['routines']} rutinas documentadas{notice}"
        + _frontier_text(frontier),
        100,
    )


#: Tablas de la frontera que se nombran en el mensaje final (``progress_message`` admite 255 caracteres); todas, en la
#: portada del Markdown.
_FRONTIER_SHOWN = 5


def _frontier_text(frontier: list[str]) -> str:
    """«; frontera del filtro: N tablas (A, B…)» o nada."""
    if not frontier:
        return ""
    names = ", ".join(frontier[:_FRONTIER_SHOWN]) + ("…" if len(frontier) > _FRONTIER_SHOWN else "")
    return f"; frontera del filtro: {len(frontier)} {'tabla' if len(frontier) == 1 else 'tablas'} ({names})"


def _mermaid_record(ctx: JobContext, markdown: MarkdownInputs | None) -> dict[str, str] | None:
    """``markdown_mermaid`` de ``run.json``: el ZIP añade ``UBW_MERMAID_JS`` en ``path``; ``sha256`` dice cuál era al
    generar (informativo: el del ZIP es el del servidor al descargar)."""
    path = ctx.settings.mermaid_js
    if markdown is None or markdown.mermaid_js_ref is None or path is None or not path.is_file():
        return None
    return {
        "mode": "referenced",
        "path": MARKDOWN_MERMAID_ARTIFACT,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def run_relationship_graph(ctx: JobContext) -> None:
    params = RelationshipGraphParams.model_validate(ctx.params)
    ctx.progress("connecting", f"Preparando la conexión «{params.connection}»")
    db_type, conn_params = ctx.connection_params(params.connection)
    target = params.table or "todas las tablas con relaciones"
    ctx.progress("running", f"Generando el grafo de {target}")
    try:
        summary = generate_graphs(
            db_type,
            conn_params,
            schema=params.schema_name,
            options=GraphOptions(
                **params.model_dump(include=set(GraphOptions.__dataclass_fields__)),
                workers=ctx.settings.graph_workers,
            ),
            output_dir=ctx.outputs("graphs"),
            progress=RunProgress(
                lambda message, pct: ctx.progress("running", message, pct),
                ctx.cancel_requested,
                ("tables",),
                {"tables": "Grafos"},
            ),
        )
    except Exception as exc:  # frontera de util_bbdd
        if is_cancellation(exc):
            ctx.logger.info("Grafo cancelado entre tablas")
            raise _job_error(exc) from None
        ctx.logger.error("Grafo fallido", extra={"exc_type": type(exc).__name__})
        raise _job_error(exc) from None
    if not summary["files"]:
        raise JobError("no_relations", Msg("jobs.doc.no_relations"))
    ctx.logger.info("Grafo generado", extra=summary)
    ctx.progress("reporting", f"{len(summary['files'])} imágenes generadas", 100)
