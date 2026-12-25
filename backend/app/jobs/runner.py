"""Subproceso de un job (ADR-002): ejecuta la operación y deja ``run.json``, ``logs/run.log`` y los artefactos.

El proceso hijo solo recibe el ``run_id``: lee la ejecución de ``config.db`` y descifra los secretos que necesite.
``finalize_run`` también la usa el worker para cerrar runs cancelados, caducados o cuyo hijo murió.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Final

from sqlalchemy import delete, select

from app import __version__
from app.core.config import get_settings
from app.core.logging import JsonFormatter
from app.db.models import Artifact, ProjectConnection, Run, utcnow
from app.db.session import new_session
from app.domain.admin_settings import effective
from app.domain.notifications import notify_run_finished
from app.domain.runs.operations import get_operation
from app.i18n import DEFAULT_LANG, Msg
from app.integrations.util_bbdd import library_version
from app.jobs.context import JobContext, JobError
from app.workspace.layout import (
    MANIFEST,
    RUN_LOG,
    TEMPLATES_INPUT,
    artifact_file,
    ensure_layout,
    run_dir,
    scan_artifacts,
    write_json_atomic,
)

logger = logging.getLogger("app.jobs.run")


class RunLogFormatter(JsonFormatter):
    """El log de la ejecución lo ven todos los miembros del proyecto: de las librerías, solo quién avisa y el tipo del
    error. Su texto puede llevar el servidor de una conexión privada o valores de las filas."""

    def format(self, record: logging.LogRecord) -> str:
        if record.name.split(".")[0] == "app":
            return super().format(record)
        exc_type = record.exc_info[0] if record.exc_info else None
        clean = logging.makeLogRecord({"name": record.name, "levelname": record.levelname, "created": record.created})
        clean.msg = "Aviso de una librería (texto omitido)"
        if exc_type is not None:
            clean.exc_type = exc_type.__name__
        return super().format(clean)


def _configure_child_logging(log_path: Path, level: str) -> None:
    """El log del hijo va solo a ``logs/run.log`` en JSON (sin secretos: nunca se registran ``conn_params``)."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(RunLogFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    # util_bbdd y los drivers pueden registrar URLs de conexión: solo sus avisos graves.
    for name in ("util_bbdd", "sqlalchemy", "urllib3"):
        logging.getLogger(name).setLevel(logging.ERROR)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _template_inputs(directory: Path | None) -> dict[str, Any]:
    """Plantillas y avisos que dejó el job en ``inputs/templates.json`` (ADR-011); vacío si no hay o no se lee."""
    if directory is None or not (path := directory / TEMPLATES_INPUT).is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError, ValueError:
        logger.warning("inputs/templates.json ilegible")
        return {}
    return data if isinstance(data, dict) else {}


def _manifest(
    run: Run,
    artifacts: list[dict[str, Any]],
    connections: list[dict[str, Any]],
    inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Contenido de ``run.json`` (solo tipos JSON: también se guarda en ``runs.manifest``)."""
    extra = inputs or {}
    return {
        "id": run.id,
        "operation": run.operation,
        "params": run.params,
        "project": {"id": run.project_id, "name": run.project.name},
        "user": {"id": run.user_id, "username": run.user.username if run.user else None},
        "connections": connections,
        "relaunched_from": run.relaunched_from,
        "versions": {"util_bbdd_web": __version__, "util_bbdd": library_version()},
        "status": run.status,
        "error_code": run.error_code,
        "error_message": run.error_message,
        "created_at": _iso(run.created_at),
        "started_at": _iso(run.started_at),
        "finished_at": _iso(run.finished_at),
        "artifacts": artifacts,
        "templates": list(extra.get("templates", [])),
        "warnings": [str(w) for w in extra.get("warnings", [])],
        **_warnings_by_format(extra.get("warnings_by_format")),
        **_markdown_mermaid(extra.get("markdown_mermaid")),
    }


def _markdown_mermaid(value: Any) -> dict[str, Any]:
    """``{"markdown_mermaid": {"mode", "path", "sha256"}}`` de una documentación con el Mermaid referenciado (G50)."""
    if not isinstance(value, dict) or value.get("mode") != "referenced":
        return {}
    return {"markdown_mermaid": {k: str(value[k]) for k in ("mode", "path", "sha256") if k in value}}


def _warnings_by_format(value: Any) -> dict[str, Any]:
    """``{"warnings_by_format": {formato: [aviso, …]}}`` de la documentación (solo si los hay y son válidos)."""
    if not isinstance(value, dict):
        return {}
    grouped = {str(k): [str(w) for w in v] for k, v in value.items() if isinstance(v, list) and v}
    return {"warnings_by_format": grouped} if grouped else {}


def _connections(db: Any, run: Run) -> list[dict[str, Any]]:
    aliases = get_operation(run.operation).connection_params(run.params) if run.operation else []
    if not aliases:
        return []
    links = db.scalars(
        select(ProjectConnection).where(
            ProjectConnection.project_id == run.project_id, ProjectConnection.alias.in_(aliases)
        )
    ).all()
    return [
        {
            "alias": link.alias,
            "connection_id": link.connection_id,
            "name": link.connection.name,
            "db_type": link.connection.db_type,
        }
        for link in links
    ]


def write_manifest(run_id: str) -> None:
    """Escribe ``run.json`` con el estado actual (sin artefactos todavía)."""
    settings = get_settings()
    with new_session() as db:
        run = db.get(Run, run_id)
        if run is None or run.workspace_path is None:
            return
        directory = run_dir(settings.workspace_dir, run.workspace_path)
        write_json_atomic(directory / MANIFEST, _manifest(run, [], _connections(db, run)))


def finalize_run(
    run_id: str,
    status: str,
    *,
    error_code: str | None = None,
    error_message: Msg | None = None,
    only_if_running: bool = True,
) -> bool:
    """Cierra un run: estado final, ``run.json``, artefactos registrados y tamaño.

    ``error_message`` se guarda como clave y parámetros (``error_detail``, ADR-015) y, compuesto en español, en
    ``error_message`` (``run.json`` y ejecuciones anteriores a la 2.1.0).

    Returns:
        ``False`` si el run ya no estaba en curso (lo cerró otro proceso).
    """
    settings = get_settings()
    with new_session() as db:
        run = db.get(Run, run_id)
        if run is None or (only_if_running and run.status != "running"):
            return False
        directory = run_dir(settings.workspace_dir, run.workspace_path) if run.workspace_path else None
        # W-10: los hashes se calculan una vez y antes de tocar el ORM, sin la transacción de escritura de SQLite
        # abierta; tras escribir ``run.json`` solo se añade el suyo.
        files = scan_artifacts(directory, skip=frozenset({MANIFEST})) if directory and directory.exists() else []
        run.status = status
        run.phase = "done"
        run.finished_at = utcnow()
        run.error_code = error_code
        run.error_detail = error_message.to_dict() if error_message else None
        run.error_message = error_message.render(DEFAULT_LANG)[:500] if error_message else None
        run.cancel_requested = False
        listed = [{"path": f.path, "kind": f.kind, "size_bytes": f.size_bytes, "sha256": f.sha256} for f in files]
        with db.no_autoflush:
            run.manifest = _manifest(run, listed, _connections(db, run), _template_inputs(directory))
        if directory is not None:
            ensure_layout(directory)
            write_json_atomic(directory / MANIFEST, run.manifest)
            files = sorted([*files, artifact_file(directory, MANIFEST)], key=lambda f: f.path)
        db.execute(delete(Artifact).where(Artifact.run_id == run.id))
        for f in files:
            db.add(
                Artifact(run_id=run.id, path=f.path, kind=f.kind, mime=f.mime, size_bytes=f.size_bytes, sha256=f.sha256)
            )
        run.size_bytes = sum(f.size_bytes for f in files)
        notify_run_finished(db, run)
        db.commit()
    return True


#: Si el contenedor supera su tope de memoria, el núcleo mata primero el proceso de mayor ``oom_score``: con +500 es
#: el job (y sus ``dot``), no el worker ni el servidor forkserver, que se llevarían por delante los demás jobs. Subirlo
#: no exige capacidades (``cap_drop: ALL``) y ``/proc`` no lo afecta ``read_only``.
OOM_SCORE_ADJ: Final = 500
OOM_SCORE_ADJ_PATH: Final = Path("/proc/self/oom_score_adj")


def raise_oom_score(path: Path = OOM_SCORE_ADJ_PATH) -> bool:
    """Hace de este proceso la víctima preferida del OOM del contenedor; ``False`` si no se pudo (p. ej. Windows)."""
    try:
        path.write_text(str(OOM_SCORE_ADJ), encoding="ascii")
    except OSError:
        return False
    return True


def run_job(run_id: str) -> None:
    """Punto de entrada del subproceso (``multiprocessing`` *forkserver* o *spawn*, ``worker_start_method``)."""
    from app.jobs.operations import IMPLEMENTATIONS

    raise_oom_score()

    settings = get_settings()
    with new_session() as db:
        run = db.get(Run, run_id)
        if run is None or run.status != "running" or run.workspace_path is None:
            return
        directory = run_dir(settings.workspace_dir, run.workspace_path)
        ctx = JobContext(
            run_id=run.id,
            project_id=run.project_id,
            operation=run.operation,
            params=dict(run.params),
            run_dir=directory,
            settings=effective(db, settings),  # ajustes administrables (ADR-012, ADR-018), p. ej. bulk_max_rows
        )
    ensure_layout(directory)
    _configure_child_logging(directory / RUN_LOG, settings.log_level)
    logger.info("Ejecución iniciada", extra={"run_id": run_id, "operation": ctx.operation})
    write_manifest(run_id)
    try:
        implementation = IMPLEMENTATIONS[ctx.operation]
        implementation(ctx)
    except JobError as exc:
        if exc.code == "cancelled":  # parada cooperativa (util_bbdd 4.1.0): la operación paró entre unidades
            logger.info("Ejecución cancelada")
            finalize_run(run_id, "cancelled", error_code="cancelled", error_message=exc.message)
            return
        logger.info("Ejecución fallida", extra={"code": exc.code})
        finalize_run(run_id, "failed", error_code=exc.code, error_message=exc.message)
        return
    except Exception as exc:  # frontera del job: el detalle (sin mensaje, que puede llevar datos) va al log
        logger.error("Error inesperado en la ejecución", extra={"exc_type": type(exc).__name__})
        finalize_run(
            run_id, "failed", error_code="job_error", error_message=Msg("jobs.unexpected", exc_type=type(exc).__name__)
        )
        return
    logger.info("Ejecución terminada")
    finalize_run(run_id, "succeeded")
