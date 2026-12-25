"""Ejecuciones: historial por proyecto, lanzamiento (202), progreso por SSE, cancelación, relanzamiento, purga,
artefactos (descarga y vista previa segura), sitio HTML generado (URL firmada, ADR-007) y ZIP en *streaming*
(ADR-002, ADR-005)."""

from __future__ import annotations

import logging
import time
from collections.abc import AsyncIterable
from pathlib import Path, PurePosixPath
from typing import Annotated, Any, Final, Literal, cast

import anyio
from fastapi import APIRouter, Depends, Query, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy.orm import object_session

from app.api.deps import ApiTokenDep, Context, CurrentUser, DbSession, SettingsDep, allow_token
from app.api.v1.schemas import MAX_PAGE_SIZE
from app.api.v1.schemas_bulk import BulkPreviewOut, BulkResultOut
from app.api.v1.schemas_diff import DiffEvolutionOut, DiffItemOut, SchemaDiffOut
from app.api.v1.schemas_dump import DumpPendingConstraintsOut, DumpPreviewOut, DumpResultOut
from app.api.v1.schemas_migrate import MigrationPlanOut, MigrationReportOut, MigrationUndoOut
from app.api.v1.schemas_projects import (
    ArtifactOut,
    MarkdownPagesOut,
    RunCreate,
    RunDetailOut,
    RunOut,
    RunPage,
    RunStatus,
)
from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import site_token, verify_site_token
from app.db.models import TERMINAL_STATUSES, Artifact, Run, User
from app.db.session import new_session
from app.domain.projects.service import get_membership
from app.domain.runs import bulks, dumps, markdown_pages, migrations, presets, service
from app.domain.runs import diff as diff_domain
from app.domain.runs.errors import ArtifactNotFoundError, RunNotFoundError, TokenOperationError
from app.domain.runs.operations import get_operation
from app.domain.runs.service import RunFilters, RunSort
from app.domain.sorting import SortOrder
from app.i18n import Msg, current_lang
from app.integrations.util_bbdd.documentation import MARKDOWN_MERMAID_ARTIFACT
from app.integrations.util_bbdd.localized import localize_dump_preview, localize_plan, localize_report
from app.workspace.layout import run_dir, zip_stream

logger = logging.getLogger(__name__)

project_router = APIRouter(prefix="/projects", tags=["runs"])
router = APIRouter(prefix="/runs", tags=["runs"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "No autenticado"}}
_404: dict[int | str, dict[str, Any]] = {404: {"description": "No existe o no eres miembro del proyecto"}}
_403: dict[int | str, dict[str, Any]] = {
    403: {"description": "Tu rol o tus permisos (escribir en una BD destino) no lo permiten, o CSRF no válido"}
}

#: Tipos con vista previa: HTML y SVG en ``iframe sandbox``; el resto como texto plano.
SANDBOXED_KINDS: Final = frozenset({"html", "graphs"})
TEXT_KINDS: Final = frozenset({"markdown", "sql", "log", "manifest"})
#: Bajo ``outputs/markdown/`` también hay ``mermaid.min.js``, ``catalog.json``, ``llms*.txt``, ``zensical.toml``…: solo
#: las páginas ``.md`` tienen vista previa (el tipo guardado no cambia; las ejecuciones antiguas también se arreglan).
MARKDOWN_PREVIEW_SUFFIXES: Final = frozenset({".md"})
#: Ficheros JSON y JSON Lines con vista previa como texto (2.4.0): ``preview.json``/``result.json`` de volcado y carga,
#: el plan y el diff, y los registros de auditoría ``*.jsonl``. Mismo permiso que su descarga.
JSON_PREVIEW_KINDS: Final = frozenset({"bulk", "dump", "plan", "diff", "audit"})
JSON_PREVIEW_SUFFIXES: Final = frozenset({".json", ".jsonl"})
#: Tipos con ZIP propio (``GET /runs/{id}/archive?format=…``): los formatos de la documentación y los grafos (2.4.0).
ArchiveFormat = Literal["word", "excel", "html", "markdown", "graphs"]
PREVIEW_MAX_BYTES: Final = 2 * 1024 * 1024
SSE_POLL_SECONDS: Final = 1.0
#: CSP de las vistas previas: sin scripts, sin peticiones salientes, origen opaco (``sandbox``).
PREVIEW_CSP: Final = "sandbox; default-src 'none'; img-src data:; style-src 'unsafe-inline'; frame-ancestors 'self'"
#: Sitio HTML de la documentación: sus scripts se ejecutan, pero con origen opaco (sin cookies, sin ``fetch`` a la
#: API ni acceso a la SPA) y solo cargan recursos del propio servidor (ADR-007). ``frame-src 'self'``: el índice
#: muestra el detalle en un iframe propio (``detailFrame``).
SITE_CSP: Final = (
    "sandbox allow-scripts allow-popups allow-downloads; default-src 'none'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'none'; "
    "frame-src 'self'; form-action 'none'; base-uri 'none'"
)
#: ``frame-ancestors`` solo en el índice raíz: el padre de las demás páginas es ese índice, con origen opaco, y ningún
#: valor de ``frame-ancestors`` lo admite (ADR-007).
SITE_ROOT_CSP: Final = SITE_CSP + "; frame-ancestors 'self'"
SITE_ROOT: Final = "outputs/html/"
_TEXT_MIMES: Final = frozenset({"text/html", "text/css", "text/javascript", "image/svg+xml"})


class PreviewUnavailableError(AppError):
    status = 415


class PreviewTooLargeError(AppError):
    status = 413


def _previewable(artifact: Artifact) -> bool:
    suffix = PurePosixPath(artifact.path).suffix.lower()
    if artifact.kind == "markdown":
        return suffix in MARKDOWN_PREVIEW_SUFFIXES
    if artifact.kind in JSON_PREVIEW_KINDS:
        return suffix in JSON_PREVIEW_SUFFIXES
    return artifact.kind in SANDBOXED_KINDS or artifact.kind in TEXT_KINDS


def _error_message(run: Run) -> str | None:
    """Fallo en el idioma de quien consulta (ADR-015); las ejecuciones anteriores a la 2.1.0 solo tienen el texto."""
    if run.error_detail:
        try:
            return Msg.from_dict(run.error_detail).render()
        except KeyError, TypeError, ValueError:
            logger.warning("error_detail ilegible", extra={"run_id": run.id})
    return run.error_message


def _run_out(run: Run, artifacts_count: int) -> RunOut:
    duration = (run.finished_at - run.started_at).total_seconds() if run.finished_at and run.started_at else None
    status_value = cast(RunStatus, run.status)  # validado por el CHECK de la columna
    return RunOut(
        id=run.id,
        project_id=run.project_id,
        project_name=run.project.name,
        operation=run.operation,
        params=run.params,
        status=status_value,
        phase=run.phase,
        progress_message=run.progress_message,
        progress_pct=run.progress_pct,
        error_code=run.error_code,
        error_message=_error_message(run),
        cancel_requested=run.cancel_requested,
        user_id=run.user_id,
        username=run.user.username if run.user else None,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        duration_seconds=duration,
        size_bytes=run.size_bytes,
        artifacts_count=artifacts_count,
        relaunched_from=run.relaunched_from,
        schedule_name=run.schedule_name,
    )


def _page(db: Any, rows: list[Run], total: int) -> RunPage:
    counts = service.artifact_count(db, [r.id for r in rows])
    return RunPage(items=[_run_out(r, counts.get(r.id, 0)) for r in rows], total=total)


def _site_url(access: service.RunAccess, user: User, settings: Settings) -> str | None:
    """URL firmada del ``index.html`` principal del sitio HTML (el menos profundo), si lo hay."""
    run = access.run
    indexes = [
        a.path
        for a in run.artifacts
        if a.kind == "html" and a.path.startswith(SITE_ROOT) and a.path.endswith("/index.html")
    ]
    if not indexes:
        return None
    index = min(indexes, key=lambda p: (p.count("/"), p))
    expires = int(time.time()) + settings.session_idle_minutes * 60
    token = site_token(settings, run_id=run.id, user_id=user.id, expires=expires)
    return f"/api/v1/runs/{run.id}/site/{token}/{index.removeprefix(SITE_ROOT)}"


def _detail(access: service.RunAccess, user: User, settings: Settings) -> RunDetailOut:
    run = access.run
    manifest: dict[str, Any] = run.manifest or {}
    base = _run_out(run, len(run.artifacts))
    artifacts = [
        ArtifactOut.model_validate(a).model_copy(update={"previewable": _previewable(a)}) for a in run.artifacts
    ]
    return RunDetailOut(
        **base.model_dump(),
        my_role=access.membership.role,
        artifacts=artifacts,
        site_url=_site_url(access, user, settings),
        warnings=[str(w) for w in manifest.get("warnings", [])],
        warnings_by_format=_warnings_by_format(manifest),
        templates_applied=_templates_applied(manifest),
        has_diff=_has_diff(run),
        relaunched_from_exists=_exists(run, run.relaunched_from),
    )


def _warnings_by_format(manifest: dict[str, Any]) -> dict[str, list[str]]:
    value = manifest.get("warnings_by_format")
    if not isinstance(value, dict):
        return {}
    return {str(k): [str(w) for w in v] for k, v in value.items() if isinstance(v, list)}


def _templates_applied(manifest: dict[str, Any]) -> dict[str, bool]:
    """Por tipo de plantilla (``word``, ``excel``, ``trace``), si se aplicó la elegida (``run.json``, ADR-011).

    Sin ``applied`` (la ejecución falló antes de saberlo) cuenta como no aplicada.
    """
    entries = manifest.get("templates")
    if not isinstance(entries, list):
        return {}
    return {str(e["kind"]): bool(e.get("applied", False)) for e in entries if isinstance(e, dict) and "kind" in e}


def _exists(run: Run, other_id: str | None) -> bool:
    """Si la ejecución ``other_id`` sigue existiendo (un admin pudo eliminarla: «Relanzada desde» sin enlace, D7)."""
    session = object_session(run)
    return other_id is not None and session is not None and session.get(Run, other_id) is not None


def _has_diff(run: Run) -> bool:
    """Si el visor de diferencias tiene qué abrir: ejecución correcta con el JSON de su diff registrado."""
    path = diff_domain.DIFF_PATHS.get(run.operation)
    return path is not None and run.status == "succeeded" and any(a.path == path for a in run.artifacts)


def _filters(status_filter: RunStatus | None, operation: str | None, user_id: int | None, q: str | None) -> RunFilters:
    return RunFilters(status=status_filter, operation=operation, user_id=user_id, q=q)


# --- historial y lanzamiento -------------------------------------------------------------------------------------


@project_router.get(
    "/{project_id}/runs", response_model=RunPage, summary="Historial de ejecuciones", responses={**_401, **_404}
)
@allow_token("runs:read")
def list_project_runs(
    project_id: int,
    user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[RunStatus | None, Query(alias="status")] = None,
    operation: Annotated[str | None, Query(max_length=32)] = None,
    user_id: Annotated[int | None, Query(ge=1)] = None,
    q: Annotated[str | None, Query(max_length=100, description="Id, operación, usuario o mensaje")] = None,
    sort: RunSort | None = None,
    order: SortOrder | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RunPage:
    """Una fila por ejecución, más recientes primero, con el número de artefactos."""
    membership = get_membership(db, user, project_id)
    rows, total = service.list_project_runs(
        db,
        membership.project,
        _filters(status_filter, operation, user_id, q),
        limit=limit,
        offset=offset,
        sort=sort,
        order=order,
    )
    return _page(db, rows, total)


@project_router.post(
    "/{project_id}/runs",
    response_model=RunOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Lanzar ejecución",
    responses={
        **_401, **_403, **_404,
        409: {"description": "Cuota superada, o una escritura en la BD destino no se admite ahora (vista previa o plan "
                             "con errores, otra escritura en curso sobre el destino, constraints sin restaurar)"},
        422: {"description": "Operación o parámetros no válidos"},
        429: {"description": "Demasiadas ejecuciones en cola"},
    },
)  # fmt: skip
@allow_token("runs:launch")
def create_run(
    project_id: int,
    body: RunCreate,
    user: CurrentUser,
    db: DbSession,
    settings: SettingsDep,
    ctx: Context,
    token: ApiTokenDep,
) -> RunOut:
    """Encola la ejecución (editores); el worker la ejecuta en un subproceso. Sigue el progreso en ``/events``.

    Con un token de API solo las operaciones del formulario (``form``): las escrituras en una BD destino exigen una
    persona que vea la vista previa y confirme.
    """
    if token is not None and not get_operation(body.operation).form:
        raise TokenOperationError(Msg("runs.token_operation", operation=body.operation))
    membership = get_membership(db, user, project_id)
    run = service.enqueue(
        db, user, membership, operation=body.operation, params=body.params, settings=settings, ctx=ctx
    )
    return _run_out(run, 0)


@project_router.post(
    "/{project_id}/presets/{preset_id}/runs",
    response_model=RunOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Lanzar una ejecución guardada",
    responses={
        **_401, **_403, **_404,
        409: {"description": "Cuota superada o la operación no se admite ahora"},
        422: {"description": "La ejecución guardada ya no es válida (parámetros o alias)"},
        429: {"description": "Demasiadas ejecuciones en cola"},
    },
)  # fmt: skip
@allow_token("runs:launch")
def launch_preset(
    project_id: int, preset_id: int, user: CurrentUser, db: DbSession, settings: SettingsDep, ctx: Context
) -> RunOut:
    """Encola la operación con los parámetros guardados, con las mismas reglas que una ejecución manual (editores)."""
    membership = get_membership(db, user, project_id)
    preset = presets.get_preset(db, membership, preset_id)
    run = presets.launch(db, user, membership, preset, settings=settings, ctx=ctx)
    return _run_out(run, 0)


@router.get("", response_model=RunPage, summary="Mis ejecuciones recientes", responses=_401)
@allow_token("runs:read")
def list_my_runs(
    user: CurrentUser,
    db: DbSession,
    status_filter: Annotated[RunStatus | None, Query(alias="status")] = None,
    operation: Annotated[str | None, Query(max_length=32)] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    sort: RunSort | None = None,
    order: SortOrder | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RunPage:
    """Ejecuciones de todos los proyectos de los que eres miembro."""
    rows, total = service.list_user_runs(
        db, user, _filters(status_filter, operation, None, q), limit=limit, offset=offset, sort=sort, order=order
    )
    return _page(db, rows, total)


# --- una ejecución -----------------------------------------------------------------------------------------------


@router.get("/{run_id}", response_model=RunDetailOut, summary="Ver ejecución", responses={**_401, **_404})
@allow_token("runs:read")
def get_run(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep, token: ApiTokenDep) -> RunDetailOut:
    """Detalle con artefactos, tu rol, avisos (por formato), plantillas aplicadas, ``site_url`` y ``has_diff``.

    Con un token de API, ``site_url`` va vacía: esa URL firmada seguiría sirviendo un rato después de revocarlo.
    """
    detail = _detail(service.get_access(db, user, run_id), user, settings)
    return detail if token is None else detail.model_copy(update={"site_url": None})


def check_visible_run(run_id: str, user: CurrentUser, db: DbSession) -> None:
    """Comprueba el acceso **antes** de abrir el stream SSE (un error dentro del generador ya no puede ser un 404).

    Suelta la conexión a ``config.db``: FastAPI no cierra la sesión de la petición hasta que acaba el stream, y unas
    pocas pestañas abiertas agotarían el pool de toda la API.
    """
    service.get_access(db, user, run_id)
    db.close()


def _snapshot(run_id: str) -> dict[str, Any] | None:
    with new_session() as db:
        run = db.get(Run, run_id)
        if run is None:
            return None
        count = service.artifact_count(db, [run_id]).get(run_id, 0)
        return _run_out(run, count).model_dump(mode="json")


@router.get(
    "/{run_id}/events",
    response_class=EventSourceResponse,
    summary="Progreso en vivo (SSE)",
    responses={**_401, **_404},
    dependencies=[Depends(check_visible_run)],
)
@allow_token("runs:read")
async def run_events(run_id: str) -> AsyncIterable[ServerSentEvent]:
    """Eventos ``run`` (instantánea al cambiar) y ``end`` al terminar; *keepalive* periódico."""
    last: dict[str, Any] | None = None
    while True:
        snapshot = await run_in_threadpool(_snapshot, run_id)
        if snapshot is None:
            yield ServerSentEvent(event="end", data={"id": run_id, "status": "gone"})
            return
        if snapshot != last:
            yield ServerSentEvent(
                event="run", data=snapshot, id=f"{run_id}-{snapshot['phase']}-{snapshot['progress_pct']}"
            )
            last = snapshot
        if snapshot["status"] in TERMINAL_STATUSES or snapshot["status"] == "purged":
            yield ServerSentEvent(event="end", data={"id": run_id, "status": snapshot["status"]})
            return
        await anyio.sleep(SSE_POLL_SECONDS)


@router.post(
    "/{run_id}/cancel", response_model=RunOut, status_code=status.HTTP_202_ACCEPTED, summary="Cancelar",
    responses={**_401, **_403, **_404, 409: {"description": "Ya terminó"}},
)  # fmt: skip
def cancel_run(run_id: str, user: CurrentUser, db: DbSession, ctx: Context) -> RunOut:
    """En cola: se cancela al momento. En curso: se pide la cancelación (``cancel_requested``).

    Las operaciones con progreso de util_bbdd paran entre unidades de trabajo (el worker termina el subproceso si no
    paran en 60 s); las escrituras en una BD destino (``migrate_apply``, ``dump_apply``, ``bulk_apply``) paran solo
    entre sentencias o lotes y el worker nunca las termina por una cancelación. El resto se termina al momento.
    """
    access = service.get_access(db, user, run_id)
    run = service.cancel(db, user, access, ctx=ctx)
    return _run_out(run, len(run.artifacts))


@router.post(
    "/{run_id}/relaunch", response_model=RunOut, status_code=status.HTTP_202_ACCEPTED, summary="Relanzar",
    responses={
        **_401, **_403, **_404,
        409: {"description": "No se puede relanzar (p. ej. ``migrate_apply``), cuota superada o la escritura en la BD "
                             "destino no se admite ahora"},
        429: {"description": "Cola llena"},
    },
)  # fmt: skip
def relaunch_run(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep, ctx: Context) -> RunOut:
    """Nueva ejecución con la misma operación y parámetros (editores), con las mismas comprobaciones que al lanzarla.
    Las operaciones que no salen en el formulario genérico (``form=false``) no se relanzan."""
    access = service.get_access(db, user, run_id)
    return _run_out(service.relaunch(db, user, access, settings=settings, ctx=ctx), 0)


@router.delete(
    "/{run_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Purgar ejecución",
    responses={
        **_401, **_403, **_404,
        409: {"description": "No ha terminado o es un volcado con constraints sin restaurar"},
    },
)  # fmt: skip
def purge_run(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep, ctx: Context) -> None:
    """Borra los ficheros de una ejecución terminada (editores); se conserva su fila con el resumen (``manifest``) y
    pasa a ``purged``."""
    access = service.get_access(db, user, run_id)
    service.purge(db, user, access, settings=settings, ctx=ctx)


# --- artefactos --------------------------------------------------------------------------------------------------

_SAFE_HEADERS: Final = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": PREVIEW_CSP}


@router.get(
    "/{run_id}/artifacts/{artifact_id}", summary="Descargar artefacto", response_class=FileResponse,
    responses={**_401, **_404},
)  # fmt: skip
@allow_token("runs:read")
def download_artifact(
    run_id: str, artifact_id: int, user: CurrentUser, db: DbSession, settings: SettingsDep
) -> FileResponse:
    """Fichero de un artefacto registrado, siempre como adjunto (``Content-Disposition: attachment``, ``nosniff``)."""
    access = service.get_access(db, user, run_id)
    artifact, path = service.get_artifact(db, access.run, artifact_id, settings)
    return FileResponse(
        path,
        media_type=artifact.mime,
        filename=path.name,
        content_disposition_type="attachment",
        headers=_SAFE_HEADERS,
    )


@router.get(
    "/{run_id}/artifacts/{artifact_id}/preview",
    summary="Vista previa de un artefacto",
    response_model=None,
    responses={
        **_401,
        **_404,
        413: {"description": "Más de 2 MB: hay que descargarlo"},
        415: {"description": "Sin vista previa (en una carpeta Markdown, solo las páginas ``.md``)"},
    },
)
@allow_token("runs:read")
def preview_artifact(
    run_id: str, artifact_id: int, user: CurrentUser, db: DbSession, settings: SettingsDep
) -> Response:
    """HTML y SVG con CSP ``sandbox`` (para un ``iframe sandbox``); páginas Markdown, SQL, log, ``run.json`` y los JSON
    de resultados como texto plano (la SPA los pinta)."""
    access = service.get_access(db, user, run_id)
    artifact, path = service.get_artifact(db, access.run, artifact_id, settings)
    if not _previewable(artifact):
        raise PreviewUnavailableError()
    if artifact.size_bytes > PREVIEW_MAX_BYTES:
        raise PreviewTooLargeError()
    if artifact.kind in SANDBOXED_KINDS:
        media = "text/html; charset=utf-8" if artifact.kind == "html" else artifact.mime
        return FileResponse(
            path, media_type=media, filename=path.name, content_disposition_type="inline", headers=_SAFE_HEADERS
        )
    return PlainTextResponse(path.read_text(encoding="utf-8", errors="replace"), headers=_SAFE_HEADERS)


@router.get(
    "/{run_id}/markdown-pages", response_model=MarkdownPagesOut, summary="Páginas de la documentación Markdown",
    responses={**_401, 404: {"description": "No existe, no eres miembro, no tiene documentación Markdown o se purgó"}},
)  # fmt: skip
@allow_token("runs:read")
def get_markdown_pages(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep) -> MarkdownPagesOut:
    """Índice de páginas de ``manifest.json`` (util_bbdd 5.4.0, G51) cruzado con los artefactos registrados."""
    access = service.get_access(db, user, run_id)
    return MarkdownPagesOut.model_validate(markdown_pages.load_pages(db, access.run, settings), from_attributes=True)


# --- diff de esquemas (Fase 6) ------------------------------------------------------------------------------------


def _items(items: list[diff_domain.DiffItem]) -> list[DiffItemOut]:
    return [DiffItemOut.model_validate(item, from_attributes=True) for item in items]


@router.get(
    "/{run_id}/diff", response_model=SchemaDiffOut, summary="Diff de una comparación de esquemas o de los cambios de una documentación",
    responses={
        **_401,
        404: {"description": "No existe, no eres miembro o la ejecución no tiene diff (o se purgó)"},
        413: {"description": "Demasiado grande para el visor"},
    },
)  # fmt: skip
@allow_token("runs:read")
def get_diff(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep) -> SchemaDiffOut:
    """Diferencias del destino respecto al origen de una ejecución ``compare`` correcta o, en una documentación
    Markdown comparada con otra anterior, los cambios respecto a ella (``docs/changes.json``)."""
    access = service.get_access(db, user, run_id)
    return SchemaDiffOut.model_validate(diff_domain.load_diff(db, access.run, settings))


@router.get(
    "/{run_id}/diff/evolution", response_model=DiffEvolutionOut, summary="Evolución respecto a otra comparación",
    responses={**_401, **_404, 413: {"description": "Demasiado grande para el visor"}},
)  # fmt: skip
@allow_token("runs:read")
def get_diff_evolution(
    run_id: str,
    baseline: Annotated[str, Query(min_length=1, max_length=32, description="Id de la comparación anterior")],
    user: CurrentUser,
    db: DbSession,
    settings: SettingsDep,
) -> DiffEvolutionOut:
    """Diferencias nuevas, resueltas y persistentes respecto a ``baseline`` (otra comparación visible)."""
    current = diff_domain.load_diff(db, service.get_access(db, user, run_id).run, settings)
    previous = diff_domain.load_diff(db, service.get_access(db, user, baseline).run, settings)
    result = diff_domain.evolution(current, previous)
    return DiffEvolutionOut(
        run_id=run_id,
        baseline_id=baseline,
        labels_match=result.labels_match,
        new=_items(result.new),
        resolved=_items(result.resolved),
        persisting=_items(result.persisting),
    )


# --- migración DDL (Fase 7) --------------------------------------------------------------------------------------


@router.get(
    "/{run_id}/plan", response_model=MigrationPlanOut, summary="Plan de una migración DDL",
    responses={**_401, **_404, 413: {"description": "Demasiado grande para el visor"}},
)  # fmt: skip
@allow_token("runs:read")
def get_plan(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep) -> MigrationPlanOut:
    """Plan guardado por una ejecución ``migrate_plan`` correcta (tablas, avisos y sentencias).

    Los avisos salen en el idioma de la petición (``Accept-Language``), no en el del Excel."""
    access = service.get_access(db, user, run_id)
    return MigrationPlanOut.model_validate(
        localize_plan(migrations.load_plan(db, access.run, settings), current_lang())
    )


@router.get(
    "/{run_id}/migration-report", response_model=MigrationReportOut, summary="Informe del modo seco o de la aplicación",
    responses={**_401, **_404},
)  # fmt: skip
@allow_token("runs:read")
def get_migration_report(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep) -> MigrationReportOut:
    """Conflictos, claves a tablas que faltan, sentencias aplicadas y fallidas de una ``migrate_apply`` (también si
    falló)."""
    return MigrationReportOut.model_validate(_migration_report(db, user, run_id, "migrate_apply", settings))


@router.get(
    "/{run_id}/undo-report", response_model=MigrationUndoOut, summary="Informe de borrar lo creado por una migración",
    responses={**_401, **_404},
)  # fmt: skip
@allow_token("runs:read")
def get_undo_report(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep) -> MigrationUndoOut:
    """Objetos que borró (o borraría) una ``migrate_undo`` y los que se quedan, con su motivo."""
    return MigrationUndoOut.model_validate(_migration_report(db, user, run_id, "migrate_undo", settings))


def _migration_report(db: DbSession, user: User, run_id: str, operation: str, settings: Settings) -> dict[str, Any]:
    run = service.get_access(db, user, run_id).run
    if run.operation != operation:
        raise ArtifactNotFoundError(Msg(f"api.runs.not_{operation}"))
    report = migrations.load_report(db, run, settings)
    if report is None:
        raise ArtifactNotFoundError()
    return {
        **localize_report(report, current_lang()),
        "apply_run": run.params.get("apply_run"),
        "confirm_text": migrations.run_confirm_text(db, run, settings),
    }


# --- volcado de datos (Fase 8) -----------------------------------------------------------------------------------


@router.get(
    "/{run_id}/dump-preview", response_model=DumpPreviewOut, summary="Vista previa (modo seco) de un volcado",
    responses={**_401, **_404, 413: {"description": "Demasiado grande para el visor"}},
)  # fmt: skip
@allow_token("runs:read")
def get_dump_preview(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep) -> DumpPreviewOut:
    """Orden de carga por FK, ciclos, filas y avisos por tabla de una ``dump_preview`` correcta.

    Los avisos salen en el idioma de la petición (``Accept-Language``); los de antes de la 3.18.0, en español."""
    access = service.get_access(db, user, run_id)
    return DumpPreviewOut.model_validate(
        localize_dump_preview(dumps.load_preview(db, access.run, settings), current_lang())
    )


@router.get(
    "/{run_id}/dump-result", response_model=DumpResultOut, summary="Resultado de un volcado",
    responses={**_401, **_404, 413: {"description": "Demasiado grande para el visor"}},
)  # fmt: skip
@allow_token("runs:read")
def get_dump_result(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep) -> DumpResultOut:
    """Filas por tabla, rechazos, constraints reactivadas y contadores PK de un ``dump_apply`` (también si falló)."""
    access = service.get_access(db, user, run_id)
    return DumpResultOut.model_validate(dumps.load_result(db, access.run, settings))


@router.get(
    "/{run_id}/dump-constraints", response_model=DumpPendingConstraintsOut,
    summary="Constraints sin restaurar de un volcado", responses={**_401, **_404},
)  # fmt: skip
@allow_token("runs:read")
def get_dump_constraints(
    run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep
) -> DumpPendingConstraintsOut:
    """Si un ``dump_apply`` dejó constraints desactivadas (su proceso murió o alguna no se reactivó) y cuáles."""
    access = service.get_access(db, user, run_id)
    return DumpPendingConstraintsOut.model_validate(dumps.pending_constraints(db, access.run, settings))


# --- carga bulk (Fase 9) -----------------------------------------------------------------------------------------


@router.get(
    "/{run_id}/bulk-preview", response_model=BulkPreviewOut, summary="Vista previa (modo seco) de una carga",
    responses={**_401, **_404},
)  # fmt: skip
@allow_token("runs:read")
def get_bulk_preview(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep) -> BulkPreviewOut:
    """Validación, filas afectadas, plan paralelo y SQL generado de una ``bulk_preview`` correcta."""
    access = service.get_access(db, user, run_id)
    return BulkPreviewOut.model_validate(bulks.load_preview(db, access.run, settings))


@router.get(
    "/{run_id}/bulk-result", response_model=BulkResultOut, summary="Resultado de una carga", responses={**_401, **_404}
)
@allow_token("runs:read")
def get_bulk_result(run_id: str, user: CurrentUser, db: DbSession, settings: SettingsDep) -> BulkResultOut:
    """Filas antes y después, rechazos y particiones de un ``bulk_apply`` (también si falló)."""
    access = service.get_access(db, user, run_id)
    return BulkResultOut.model_validate(bulks.load_result(db, access.run, settings))


_SITE_HEADERS: Final = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "private, max-age=300",
    # Las pestañas que abre el sitio (target="_blank") heredan su sandbox, y el navegador bloquea una ventana con
    # sandbox cuya respuesta trae otro COOP (ERR_BLOCKED_BY_RESPONSE). El middleware no lo pisa (ADR-007).
    "Cross-Origin-Opener-Policy": "unsafe-none",
}


def _site_csp(path: str) -> str:
    """CSP de un fichero del sitio: solo el índice raíz (``<dir>/index.html``, el de ``site_url``) lleva
    ``frame-ancestors``."""
    return SITE_ROOT_CSP if path.count("/") == 1 and path.endswith("/index.html") else SITE_CSP


@router.get(
    "/{run_id}/site/{token}/{path:path}", summary="Sitio HTML generado (URL firmada)", response_class=FileResponse,
    responses={404: {"description": "Token no válido o caducado, sin acceso o fichero no registrado"}},
)  # fmt: skip
def site_file(run_id: str, token: str, path: str, db: DbSession, settings: SettingsDep) -> FileResponse:
    """Fichero del sitio HTML (``outputs/html/**``) para el ``iframe`` con origen opaco, que no envía la cookie.

    El token (``site_url`` del detalle) identifica al usuario; en cada petición se comprueba que sigue activo y es
    miembro del proyecto. Solo se sirven artefactos registrados de tipo ``html``.
    """
    user_id = verify_site_token(settings, token, run_id=run_id, now=int(time.time()))
    user = db.get(User, user_id) if user_id is not None else None
    if user is None or not user.is_active:
        raise RunNotFoundError()
    access = service.get_access(db, user, run_id)
    artifact, file = service.get_artifact_by_path(db, access.run, SITE_ROOT + path, settings)
    if artifact.kind != "html":
        raise ArtifactNotFoundError()
    media = f"{artifact.mime}; charset=utf-8" if artifact.mime in _TEXT_MIMES else artifact.mime
    headers = {**_SITE_HEADERS, "Content-Security-Policy": _site_csp(path)}
    return FileResponse(file, media_type=media, content_disposition_type="inline", headers=headers)


@router.get(
    "/{run_id}/archive", summary="Descargar ZIP de la ejecución", response_class=StreamingResponse,
    responses={
        200: {"description": "ZIP; con ``X-UBW-Warning`` si falta el Mermaid de la documentación Markdown en el servidor"},
        **_401,
        404: {"description": "No existe, no eres miembro, no tiene artefactos o no tiene ese formato"},
        422: {"description": "Formato no válido"},
    },
)  # fmt: skip
@allow_token("runs:read")
def download_archive(
    run_id: str,
    user: CurrentUser,
    db: DbSession,
    settings: SettingsDep,
    archive_format: Annotated[
        ArchiveFormat | None,
        Query(alias="format", description="Solo los artefactos de ese tipo (formato de la documentación o grafos)"),
    ] = None,
) -> StreamingResponse:
    """ZIP generado al vuelo con todos los artefactos registrados o, con ``format``, solo los de ese tipo."""
    access = service.get_access(db, user, run_id)
    run = access.run
    paths = [a.path for a in run.artifacts if archive_format is None or a.kind == archive_format]
    if run.workspace_path is None or not paths:
        raise ArtifactNotFoundError(
            Msg("api.runs.no_artifacts") if archive_format is None else Msg("api.runs.no_artifacts_of_format")
        )
    directory = run_dir(settings.workspace_dir, run.workspace_path)
    prefix = directory.name
    filename = prefix if archive_format is None else f"{prefix}_{archive_format}"
    extras, missing = _archive_extras(run, archive_format, paths, settings)
    headers = {"Content-Disposition": f'attachment; filename="{filename}.zip"', "X-Content-Type-Options": "nosniff"}
    if missing:
        headers["X-UBW-Warning"] = MERMAID_MISSING_WARNING
    return StreamingResponse(
        zip_stream(directory, paths, prefix=prefix, extras=extras), media_type="application/zip", headers=headers
    )


#: Cabecera del ZIP cuando falta el Mermaid referenciado (ASCII: va en una cabecera HTTP).
MERMAID_MISSING_WARNING: Final = "mermaid.min.js no esta en el servidor: el sitio Markdown cargara Mermaid de Internet"


def _archive_extras(
    run: Run, archive_format: str | None, paths: list[str], settings: Settings
) -> tuple[list[tuple[str, Path]], bool]:
    """Mermaid de ``UBW_MERMAID_JS`` para el ZIP de una documentación que lo referencia sin copiarlo (G50).

    Solo en el ZIP completo y en el Markdown, si ``run.json`` dice ``referenced`` y la ejecución no tiene ya su copia
    (las anteriores a la 1.13.0 la guardan). La ruta dentro del ZIP es la constante del artefacto, no la de
    ``run.json``. Devuelve también si falta el fichero en el servidor.
    """
    if archive_format not in (None, "markdown"):
        return [], False
    mermaid = (run.manifest or {}).get("markdown_mermaid")
    if not isinstance(mermaid, dict) or mermaid.get("mode") != "referenced" or MARKDOWN_MERMAID_ARTIFACT in paths:
        return [], False
    source = settings.mermaid_js
    if source is None or not source.is_file():
        return [], True
    return [(MARKDOWN_MERMAID_ARTIFACT, source)], False
