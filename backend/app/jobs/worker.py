"""Proceso worker (ADR-002): reclama ejecuciones de la cola y lanza un subproceso por job.

Uso::

    python -m app.jobs.worker

El bucle reclama hasta ``UBW_WORKER_CONCURRENCY`` jobs (o lo que fije un admin, ADR-018), emite latidos, aplica
cancelaciones, timeouts y el tope de memoria por job terminando el subproceso, cierra como ``worker_crash`` los hijos
que mueren sin estado final (``out_of_memory`` si los mató el OOM del cgroup), recupera huérfanos de un worker
anterior al arrancar y cada minuto (y, si era un volcado que dejó constraints desactivadas, encola su restauración) y aplica la retención del workspace y la purga por cuota (al arrancar, cada hora y cuando un admin pulsa
«Aplicar ahora»), con los ajustes efectivos de ADR-012. También lanza las ejecuciones programadas a su hora (M3). Termina limpio con ``SIGTERM``/``SIGINT``:
los jobs en curso se terminan y quedan como ``interrupted``. Un error pasajero de ``config.db`` (``database is locked``)
no lo para: se registra y la vuelta siguiente lo reintenta.
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import threading
import time
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timedelta
from multiprocessing.process import BaseProcess
from pathlib import Path
from typing import Final

from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.core import memory
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.processes import Processes, process_context, start_forkserver
from app.core.ulid import new_ulid
from app.db.models import Run, utcnow
from app.db.session import new_session
from app.domain.identity import transfer
from app.domain.identity.audit import RequestContext
from app.domain.runs.dumps import enqueue_automatic_restore
from app.domain.runs.limit_settings import effective_limits
from app.domain.runs.limits import format_duration, idle_timeout, job_timeout
from app.domain.runs.schedules import fire_due
from app.domain.runs.service import apply_retention
from app.domain.storage.purge import purge_over_quota
from app.domain.storage.settings import effective_settings, maintenance_requested_since
from app.domain.uploads.service import purge_old_uploads
from app.i18n import Msg
from app.jobs import queue
from app.jobs.runner import finalize_run, run_job

logger = logging.getLogger(__name__)

RETENTION_INTERVAL: Final = 3600.0
#: Cada cuánto busca el worker ejecuciones huérfanas y cuánto deben llevar sin latido. Es más que ``stale_after`` (el del
#: arranque): otro worker vivo puede retrasar sus latidos, p. ej. mientras aplica la retención.
ORPHANS_INTERVAL: Final = 60.0
ORPHANS_STALE_AFTER: Final = timedelta(minutes=5)
#: Cada cuánto relee el worker los límites de tiempo y de capacidad que cambian los admins (ADR-017, ADR-018).
LIMITS_REFRESH: Final = 10.0
#: Origen de lo que audita el worker por su cuenta (purga por cuota).
WORKER_CONTEXT: Final = RequestContext(ip=None, user_agent="worker")
TERMINATE_GRACE: Final = 5.0
#: Operaciones que paran por sí mismas al pedir la cancelación (``util_bbdd.progress``, GAPS G1): el worker les deja
#: ``COOPERATIVE_CANCEL_GRACE`` segundos antes de terminar el subproceso (ADR-002).
COOPERATIVE_OPERATIONS: Final = frozenset({"documentation", "relationship_graph", "compare"})
COOPERATIVE_CANCEL_GRACE: Final = 60.0
#: Operaciones que solo paran por sí mismas: al cancelarlas el worker **nunca** termina el subproceso (cortaría una
#: sentencia DDL o un lote a medias y, en un volcado, dejaría constraints desactivadas); solo el ``job_timeout`` y el
#: tope de memoria por job lo hacen (ADR-008, ADR-009, ADR-010, ADR-018), con la restauración de ``_restore_after``.
CANCEL_BETWEEN_STEPS_ONLY: Final = frozenset({"migrate_apply", "migrate_undo", "dump_apply", "bulk_apply"})
#: Módulos que el servidor ``forkserver`` importa una sola vez (W-12, ADR-002); con ellos llegan util_bbdd, pandas y
#: SQLAlchemy. Medido el 2026-12-21: cada job arranca en 0,05-0,08 s en vez de 2,5 s, y su memoria propia (PSS) baja de
#: 160 a 70 MB. Importarlos no debe abrir conexiones ni hilos: el servidor hace ``fork`` de sí mismo para cada job
#: (lo comprueba ``tests/unit/test_worker_start_method.py``).
JOB_PRELOAD: Final = ("app.jobs.runner", "app.jobs.operations")
#: Contadores de memoria del cgroup v2 del contenedor: ``oom_kill`` sube cada vez que el núcleo mata un proceso por
#: superar ``mem_limit`` (``UBW_WORKER_MEM_LIMIT``). Sin cgroup v2 (o fuera de un contenedor) no existe.
OOM_EVENTS: Final = Path("/sys/fs/cgroup/memory.events")
#: Un hijo muerto por una señal (el OOM manda ``SIGKILL``) se atribuye a un ``oom_kill`` visto en los últimos
#: segundos: el contador sube al matar y el worker ve el proceso muerto en un ``tick`` posterior.
OOM_CLAIM_WINDOW: Final = 60.0


def oom_kills(path: Path = OOM_EVENTS) -> int | None:
    """Valor de ``oom_kill`` de ``memory.events``, o ``None`` si no se puede leer."""
    try:
        lines = path.read_text(encoding="ascii").splitlines()
    except OSError:
        return None
    for line in lines:
        key, _, value = line.partition(" ")
        if key == "oom_kill" and value.strip().isdigit():
            return int(value)
    return None


def job_context(method: str) -> Processes:
    """Contexto de ``multiprocessing`` para los jobs: ``forkserver`` con ``JOB_PRELOAD`` o ``spawn``.

    Sin ``forkserver`` en la plataforma (Windows), ``spawn``. El servidor ``forkserver`` es único por proceso y hereda
    el entorno y ``sys.path`` del worker al arrancar: lo arranca ``Worker.start``.
    """
    ctx = process_context(method, JOB_PRELOAD)
    if ctx.get_start_method() != method:
        logger.warning("forkserver no está disponible en esta plataforma: los jobs arrancan con spawn")
    return ctx


@dataclass
class _Child:
    process: BaseProcess
    started: float
    operation: str = ""
    #: Cuándo vio el worker la cancelación de una operación cooperativa (``None``: aún no).
    cancel_seen: float | None = None
    #: Último progreso visto (fase, mensaje, %) y cuándo cambió, para el límite por inactividad (ADR-017).
    progress: tuple[str | None, str | None, int | None] | None = None
    progress_at: float | None = None
    #: Pico de RSS medido del job y sus descendientes (bytes; 0 sin medida), para el log al terminar (ADR-018).
    peak_rss: int = 0
    #: Cierre decidido (estado, código y mensaje) y aún sin guardar: si ``config.db`` falla, ``reap`` lo reintenta.
    closing: tuple[str, str, Msg] | None = None


class Worker:
    """Bucle del worker; ``tick()`` hace una iteración (los tests lo llaman directamente)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.id = f"{socket.gethostname()}-{os.getpid()}-{new_ulid()[-6:]}"
        self.children: dict[str, _Child] = {}
        self._ctx = job_context(settings.worker_start_method)
        self._last_retention = 0.0
        self._last_orphans = 0.0
        self._maintained_at: datetime | None = None
        self._memory_warned = False
        self.oom_events = OOM_EVENTS
        self._oom_seen: int | None = None
        self._oom_pending: list[float] = []

    @property
    def stale_after(self) -> timedelta:
        return timedelta(seconds=max(30.0, self.settings.worker_poll_seconds * 10))

    def start(self) -> None:
        with new_session() as db:
            queue.register_worker(db, self.id, pid=os.getpid(), hostname=socket.gethostname())
        self._track_oom()
        self.recover_transfers()
        self.recover_orphans(self.stale_after)
        self.maintenance(force=True)
        start_method = self._ctx.get_start_method()
        if start_method == "forkserver":  # precarga (unos 3 s) ya, en segundo plano; un job que llegue antes la espera
            start_forkserver()
        logger.info(
            "Worker iniciado",
            extra={
                "worker_id": self.id, "concurrency": self.settings.worker_concurrency, "start_method": start_method,
            },
        )  # fmt: skip

    def recover_transfers(self) -> int:
        """Resuelve las transferencias de usuario interrumpidas entre mover carpetas y confirmar (ADR-013)."""
        with new_session() as db:
            resolved = transfer.recover_transfers(db, self.settings)
        if resolved:
            logger.warning("Transferencias interrumpidas resueltas", extra={"journals": resolved})
        return resolved

    def orphans(self) -> None:
        """Repaso periódico: los huérfanos de un worker que murió poco antes de arrancar este aún tenían un latido
        reciente, y una reclamación cortada a medias deja un run propio sin proceso."""
        now = time.monotonic()
        if now - self._last_orphans >= ORPHANS_INTERVAL:
            self.recover_orphans(max(self.stale_after, ORPHANS_STALE_AFTER))

    def recover_orphans(self, stale_after: timedelta) -> list[str]:
        self._last_orphans = time.monotonic()
        with new_session() as db:
            orphans = queue.stale_running(db, stale_after=stale_after, exclude_runs=list(self.children))
        for run_id in orphans:
            finalize_run(run_id, "failed", error_code="interrupted", error_message=Msg("jobs.interrupted"))
            self._restore_after(run_id)
        if orphans:
            logger.warning("Ejecuciones huérfanas cerradas", extra={"runs": orphans})
        return orphans

    def maintenance(self, *, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_retention < RETENTION_INTERVAL and not self._requested():
            return
        self._last_retention = now
        self._maintained_at = utcnow()
        try:
            with new_session() as db:
                effective = effective_settings(db, self.settings)
                apply_retention(db, effective)
                purge_old_uploads(db, effective)
                purge_over_quota(db, effective, ctx=WORKER_CONTEXT)
        except Exception as exc:  # la retención nunca debe parar el worker
            logger.error("Fallo aplicando la retención", extra={"exc_type": type(exc).__name__})

    def _requested(self) -> bool:
        """Un admin pidió aplicar ya el mantenimiento («Aplicar ahora») después de la última pasada."""
        try:
            with new_session() as db:
                return maintenance_requested_since(db, self._maintained_at)
        except Exception as exc:  # leer la petición nunca debe parar el worker
            logger.error("Fallo leyendo la petición de mantenimiento", extra={"exc_type": type(exc).__name__})
            return False

    def _stop_child(self, run_id: str, status: str, code: str, message: Msg, *, kill: list[int] | None = None) -> None:
        """Termina el job (y antes, ``kill``: sus descendientes ya localizados) y cierra el run."""
        child = self.children[run_id]
        child.closing = (status, code, message)
        sigkill = getattr(signal, "SIGKILL", signal.SIGTERM)  # Windows no tiene SIGKILL (ni /proc: ``kill`` vacío)
        for pid in kill or ():
            with suppress(ProcessLookupError, PermissionError):
                os.kill(pid, sigkill)
        child.process.terminate()
        child.process.join(TERMINATE_GRACE)
        if child.process.is_alive():
            child.process.kill()
            child.process.join(TERMINATE_GRACE)
        finalize_run(run_id, status, error_code=code, error_message=message)
        del self.children[run_id]  # después de guardar el cierre: si falla, lo reintenta ``reap``
        logger.info("Job detenido", extra={"run_id": run_id, "status": status, "code": code})
        self._log_peak(run_id, child)
        self._restore_after(run_id)

    def _restore_after(self, run_id: str) -> None:
        """Si el proceso de un volcado murió con constraints desactivadas (diario pendiente), encola su restauración
        (``dump_restore``, G31); el job aplica los mismos controles que una manual."""
        try:
            with new_session() as db:
                restore_id = enqueue_automatic_restore(db, run_id, self.settings, ctx=WORKER_CONTEXT)
        except Exception as exc:  # restaurar nunca debe parar el worker
            logger.error(
                "Fallo encolando la restauración de constraints",
                extra={"run_id": run_id, "exc_type": type(exc).__name__},
            )
            return
        if restore_id:
            logger.warning("Restauración de constraints encolada", extra={"run_id": run_id, "restore_run": restore_id})

    def reap(self) -> None:
        """Retira los hijos terminados; si murieron sin cerrar el run, lo cierra como ``worker_crash`` u
        ``out_of_memory`` (muerto por una señal con un ``oom_kill`` reciente del cgroup)."""
        dead = [(run_id, child) for run_id, child in self.children.items() if not child.process.is_alive()]
        self._track_oom()  # después de ver los muertos: el contador ya contó su muerte
        for run_id, child in dead:
            child.process.join()
            exitcode = child.process.exitcode
            if child.closing is None:
                if exitcode is not None and exitcode < 0 and self._claim_oom():  # muerto por una señal (OOM: SIGKILL)
                    child.closing = ("failed", "out_of_memory", Msg("jobs.out_of_memory"))
                else:
                    child.closing = ("failed", "worker_crash", Msg("jobs.worker_crash", exitcode=exitcode))
            status, code, message = child.closing
            closed = finalize_run(run_id, status, error_code=code, error_message=message)
            del self.children[run_id]  # después de guardar el cierre: si falla, se reintenta en la vuelta siguiente
            self._log_peak(run_id, child)
            if closed:
                logger.warning("Job sin estado final", extra={"run_id": run_id, "exitcode": exitcode, "code": code})
                self._restore_after(run_id)

    def _track_oom(self) -> None:
        """Anota los ``oom_kill`` nuevos del cgroup desde la lectura anterior."""
        current = oom_kills(self.oom_events)
        if current is None:
            return
        if self._oom_seen is not None and current > self._oom_seen:
            self._oom_pending.extend([time.monotonic()] * (current - self._oom_seen))
        self._oom_seen = current

    def _claim_oom(self) -> bool:
        """Atribuye un ``oom_kill`` reciente y sin dueño a un hijo muerto por una señal."""
        limit = time.monotonic() - OOM_CLAIM_WINDOW
        self._oom_pending = [t for t in self._oom_pending if t >= limit]
        if not self._oom_pending:
            return False
        self._oom_pending.pop(0)
        return True

    def enforce(self) -> None:
        """Cancelaciones pedidas y timeouts."""
        with new_session() as db:
            to_cancel = queue.cancel_requested(db, list(self.children))
        now = time.monotonic()
        for run_id in to_cancel:
            child = self.children[run_id]
            if child.operation in CANCEL_BETWEEN_STEPS_ONLY:
                if child.cancel_seen is None:
                    child.cancel_seen = now
                    logger.info("Cancelación entre pasos pedida", extra={"run_id": run_id})
                continue
            if child.operation in COOPERATIVE_OPERATIONS:
                if child.cancel_seen is None:
                    child.cancel_seen = now
                    logger.info("Cancelación cooperativa pedida", extra={"run_id": run_id})
                if now - child.cancel_seen < COOPERATIVE_CANCEL_GRACE:
                    continue
            self._stop_child(run_id, "cancelled", "cancelled", Msg("jobs.cancelled_by_user"))
        self._enforce_limits()

    def _enforce_limits(self) -> None:
        """Máximo por operación e inactividad (ADR-017); los ficheros ya generados se registran al cerrar."""
        now = time.monotonic()
        limits = self._limits(now)
        tracked = self._track_progress(now, limits)
        for run_id, child in list(self.children.items()):
            limit = job_timeout(child.operation, limits)
            # Sin progreso leído en esta vuelta no se juzga la inactividad (un fallo de la BD no mata un grafo sano).
            idle = idle_timeout(child.operation, limits) if tracked else None
            if now - child.started > limit:
                code, key, seconds = "job_timeout", "jobs.timeout_after", limit
            elif idle is not None and now - (child.progress_at or child.started) > idle:
                code, key, seconds = "job_idle_timeout", "jobs.idle_timeout", idle
            else:
                continue
            message = Msg(key, duration=format_duration(seconds), progress=self._progress_text(run_id))
            self._stop_child(run_id, "failed", code, message)
        self._enforce_memory(limits)

    def _enforce_memory(self, limits: Settings) -> None:
        """Mide la memoria de cada job (con sus descendientes), anota su pico y detiene el que pase del tope
        (``job_memory_limit_mb``; ``0`` sin tope, ADR-018). Sin ``/proc`` no se mide."""
        if not self.children:
            return
        try:
            table = memory.ProcessTable.read()
        except OSError as exc:  # medir nunca debe parar el worker
            logger.error("Fallo leyendo la memoria de los jobs", extra={"exc_type": type(exc).__name__})
            return
        if table is None:
            if limits.job_memory_limit_mb and not self._memory_warned:
                logger.warning("Sin /proc: el tope de memoria por job no se aplica", extra={"worker_id": self.id})
                self._memory_warned = True
            return
        limit = limits.job_memory_limit_mb * memory.MB
        for run_id, child in list(self.children.items()):
            if child.process.pid is None:
                continue
            rss, descendants = table.tree_rss_bytes(child.process.pid)
            child.peak_rss = max(child.peak_rss, rss)
            if limit and rss > limit:
                message = Msg(
                    "jobs.memory_limit", limit_mb=limits.job_memory_limit_mb, used_mb=rss // memory.MB,
                    progress=self._progress_text(run_id),
                )  # fmt: skip
                self._stop_child(run_id, "failed", "job_memory_limit", message, kill=descendants)

    @staticmethod
    def _log_peak(run_id: str, child: _Child) -> None:
        """Pico de memoria del job (para elegir con datos el tope por job y el del contenedor)."""
        if child.peak_rss:
            logger.info(
                "Memoria del job", extra={"run_id": run_id, "operation": child.operation,
                                          "peak_rss_mb": round(child.peak_rss / memory.MB)},
            )  # fmt: skip

    def _limits(self, now: float) -> Settings:
        """Límites efectivos (variables + cambios de los admins), releídos cada ``LIMITS_REFRESH`` segundos; si la BD
        falla, los últimos leídos o los de las variables."""
        cached: tuple[float, Settings] | None = getattr(self, "_limits_cache", None)
        if cached is not None and now - cached[0] < LIMITS_REFRESH:
            return cached[1]
        try:
            with new_session() as db:
                limits = effective_limits(db, self.settings)
        except Exception as exc:  # leer los límites nunca debe parar el worker
            logger.error("Fallo leyendo los límites de tiempo", extra={"exc_type": type(exc).__name__})
            return cached[1] if cached is not None else self.settings
        self._limits_cache = (now, limits)
        return limits

    def _track_progress(self, now: float, limits: Settings) -> bool:
        """Anota cuándo cambió el progreso de las operaciones con límite por inactividad; ``False`` si no se pudo leer
        (una excepción aquí saldría de ``tick`` y pararía el worker con todos sus jobs)."""
        watched = [run_id for run_id, c in self.children.items() if idle_timeout(c.operation, limits)]
        if not watched:
            return True
        try:
            with new_session() as db:
                rows = db.execute(
                    select(Run.id, Run.phase, Run.progress_message, Run.progress_pct).where(Run.id.in_(watched))
                ).all()
        except Exception as exc:  # leer el progreso nunca debe parar el worker
            logger.error("Fallo leyendo el progreso", extra={"exc_type": type(exc).__name__})
            return False
        for run_id, phase, message, pct in rows:
            child = self.children[run_id]
            if child.progress != (phase, message, pct):
                child.progress, child.progress_at = (phase, message, pct), now
        return True

    @staticmethod
    def _progress_text(run_id: str) -> str:
        """Último mensaje de progreso del run (para el motivo de la parada) o «—»."""
        try:
            with new_session() as db:
                message = db.scalar(select(Run.progress_message).where(Run.id == run_id))
        except Exception:  # el motivo nunca debe impedir parar el job
            message = None
        return message or "—"

    def claim(self) -> None:
        concurrency = self._limits(time.monotonic()).worker_concurrency  # administrable (ADR-018)
        while len(self.children) < concurrency:
            with new_session() as db:
                claimed = queue.claim_next(db, self.id)
            if claimed is None:
                return
            run_id, operation = claimed
            process = self._ctx.Process(target=run_job, args=(run_id,), name=f"job-{run_id}")
            process.start()
            self.children[run_id] = _Child(process=process, started=time.monotonic(), operation=operation)
            logger.info("Job lanzado", extra={"run_id": run_id, "pid": process.pid})

    def schedules(self) -> None:
        """Encola las ejecuciones programadas cuya hora ha llegado (M3)."""
        try:
            with new_session() as db:
                fire_due(db, settings=self._limits(time.monotonic()), ctx=WORKER_CONTEXT)
        except Exception as exc:  # una programación nunca debe parar el worker
            logger.error("Fallo lanzando las programaciones", extra={"exc_type": type(exc).__name__})

    def tick(self) -> None:
        with new_session() as db:
            queue.heartbeat(db, self.id, list(self.children))
        self.reap()
        self.enforce()
        self.schedules()
        self.claim()
        self.orphans()
        self.maintenance()

    def shutdown(self) -> None:
        for run_id in list(self.children):
            try:
                self._stop_child(run_id, "failed", "interrupted", Msg("jobs.interrupted"))
            except OperationalError as exc:  # el proceso ya está parado: el run lo cierra el siguiente worker
                logger.error("Fallo de config.db cerrando un job", extra={"run_id": run_id, "reason": str(exc.orig)})
        try:
            with new_session() as db:
                queue.unregister_worker(db, self.id)
        except OperationalError as exc:
            logger.error("Fallo de config.db dando de baja el worker", extra={"reason": str(exc.orig)})
        logger.info("Worker detenido", extra={"worker_id": self.id})

    def run_forever(self, stop: threading.Event) -> None:
        self.start()
        try:
            while not stop.is_set():
                try:
                    self.tick()
                except OperationalError as exc:  # ``database is locked`` u otro fallo pasajero: los jobs siguen
                    logger.error("Fallo de config.db; se reintenta", extra={"reason": str(exc.orig)})
                stop.wait(self.settings.worker_poll_seconds)
        finally:
            self.shutdown()


def main() -> int:
    settings = get_settings()
    configure_logging(settings.log_level)
    stop = threading.Event()

    def _handle(signum: int, _: object) -> None:
        logger.info("Señal recibida", extra={"signal": signal.Signals(signum).name})
        stop.set()

    signal.signal(signal.SIGINT, _handle)
    signal.signal(signal.SIGTERM, _handle)
    Worker(settings).run_forever(stop)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
