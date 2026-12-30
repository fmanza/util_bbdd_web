"""Ejecución de una tarea de util_bbdd en un subproceso con timeout (ADR-002).

Un driver colgado no bloquea la API: el hijo se mata al vencer el timeout. Los argumentos (con los
``conn_params`` y la contraseña) viajan por la tubería de ``multiprocessing``, nunca por argv ni por el entorno. El hijo
desactiva el logging y la salida estándar, porque util_bbdd y los drivers pueden escribir la URL de conexión.

Al padre solo vuelve el resultado de la tarea (tipos simples) o un error saneado: un código, el tipo de la excepción
y, únicamente si la excepción es ``PublicError``, un mensaje que la tarea ha decidido mostrar (un :class:`Msg`, que
viaja como diccionario y el padre compone en el idioma de la petición, ADR-015).

El hijo arranca con *spawn* salvo en el proceso de la API, que llama a :func:`configure` al arrancar: allí, con
``forkserver``, sale de un servidor que ya tiene util_bbdd importada (``ISOLATED_PRELOAD``: 0,023 s por tarea en vez de
0,35 s). Los argumentos los escribe el padre en una tubería directa al hijo: el servidor no los ve (ADR-002). Dentro de
un job (hijo del ``forkserver`` del worker) no se llama a :func:`configure` y se sigue con *spawn*.
"""

from __future__ import annotations

import contextlib
import importlib
import io
import logging
import multiprocessing
import sys
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess
from typing import Any, Final, Literal

from app.core.processes import Processes, process_context, start_forkserver
from app.i18n import LocalizedError, Msg

logger = logging.getLogger(__name__)

ErrorCode = Literal[
    "driver_missing",
    "oracle_client_failed",
    "invalid_config",
    "connection_failed",
    "timeout",
    "query_error",
    "not_read_only",
    "unknown",
]


class PublicError(LocalizedError):
    """Error cuyo ``code`` y ``msg`` puede ver el usuario (la tarea garantiza que no llevan secretos)."""

    def __init__(self, code: ErrorCode, msg: Msg) -> None:
        super().__init__(msg)
        self.code = code


@dataclass(frozen=True)
class TaskError:
    """Error de la tarea: ``code`` para el usuario, ``exc_type`` solo para el log y ``message`` si es público."""

    code: ErrorCode
    exc_type: str
    message: Msg | None = None


@dataclass(frozen=True)
class TaskResult:
    """Resultado de :func:`run_isolated`."""

    value: Any
    error: TaskError | None
    duration_ms: int

    @property
    def ok(self) -> bool:
        return self.error is None


#: Código de la web por ``category`` de util_bbdd (7.1.0, G63); ``other`` sigue al respaldo por tipo.
_BY_CATEGORY: Final[dict[str, ErrorCode]] = {
    "driver": "driver_missing",
    "timeout": "timeout",
    "config": "invalid_config",
    "connection": "connection_failed",
}


def classify(exc: BaseException) -> ErrorCode:
    """Código estable a partir de la familia del error (nunca de su mensaje).

    Las excepciones de util_bbdd traen su familia (``category``, 7.1.0); las demás, y las de familia ``other``, se
    clasifican por su tipo de Python. El Instant Client de Oracle que no carga tiene código propio: el driver sí está,
    y lo que falta es de la imagen (``libaio``) o de la carpeta del cliente.
    """
    if isinstance(exc, PublicError):
        return exc.code
    if getattr(exc, "code", None) == "ORACLE_CLIENT_INIT_FAILED":  # util_bbdd 11.3.0; antes, ``connection_failed``
        return "oracle_client_failed"
    code = _BY_CATEGORY.get(str(getattr(exc, "category", "")))
    if code is not None:
        return code
    if isinstance(exc, ImportError):  # incluye ModuleNotFoundError
        return "driver_missing"
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, ValueError | TypeError | KeyError):
        return "invalid_config"
    if isinstance(exc, OSError):
        return "connection_failed"
    return "unknown"


#: Lo que importa una vez el servidor ``forkserver`` de la API. ``probe``, ``metadata`` y ``sql`` solo importan
#: util_bbdd dentro de cada tarea, así que va aparte: sin ella la mejora medida es del 40 % y con ella del 93 %
#: (2026-12-22). Sin drivers: un driver nativo cargado en el servidor sería estado compartido por todos los hijos.
#: Importarlos no debe abrir hilos ni conexiones (lo comprueba ``tests/unit/test_isolated_start_method.py``).
ISOLATED_PRELOAD: Final = (
    "util_bbdd",
    "app.integrations.util_bbdd.probe",
    "app.integrations.util_bbdd.metadata",
    "app.integrations.util_bbdd.sql",
    "app.integrations.util_bbdd.databases",
)

_lock = threading.Lock()
_context: Processes | None = None


def configure(method: str, extra_preload: Sequence[str] = ()) -> str:
    """Elige cómo arrancan las tareas aisladas de **este** proceso (solo lo llama la API al arrancar).

    Con ``forkserver``, fija la precarga (``ISOLATED_PRELOAD`` más ``extra_preload``) y arranca ya el servidor, para
    que la primera tarea no la pague. Sin ``forkserver`` en la plataforma (Windows), ``spawn`` con un aviso.

    Args:
        method: ``forkserver`` o ``spawn``.
        extra_preload: Módulos de otras tareas que lanza la API (los pasa ``main.py``, que compone la aplicación:
            ``integrations`` no depende de ``domain``). Mismas reglas: importarlos no abre hilos ni conexiones.

    Returns:
        El método que queda en uso.
    """
    global _context
    ctx = process_context(method, (*ISOLATED_PRELOAD, *extra_preload))
    start_method = ctx.get_start_method()
    if start_method != method:
        logger.warning("forkserver no está disponible en esta plataforma: las tareas aisladas arrancan con spawn")
    if start_method == "forkserver":
        start_forkserver()
    with _lock:
        _context = ctx
    return start_method


def start_method() -> str:
    """Método con el que arrancan ahora las tareas aisladas de este proceso (*spawn* si no se llamó a ``configure``)."""
    return _current().get_start_method()


def _current() -> Processes:
    with _lock:
        return _context if _context is not None else process_context("spawn")


def _child(send: Connection, target: str, kwargs: dict[str, Any]) -> None:
    logging.disable(logging.CRITICAL)
    sys.stdout = sys.stderr = io.StringIO()
    payload: dict[str, Any]
    try:
        module_name, function_name = target.split(":")
        function = getattr(importlib.import_module(module_name), function_name)
        payload = {"ok": True, "value": function(**kwargs)}
    except BaseException as exc:  # frontera del proceso: todo se reduce a un código (y un mensaje si es público)
        message = exc.msg.to_dict() if isinstance(exc, PublicError) else None
        payload = {"ok": False, "error": (classify(exc), type(exc).__name__, message)}
    with contextlib.suppress(Exception):
        send.send(payload)
    send.close()


def _elapsed(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


def _start(ctx: Processes, send: object, target: str, kwargs: dict[str, Any]) -> BaseProcess:
    """Arranca el hijo. Si el servidor ``forkserver`` murió (OOM, ``kill``), la primera conexión falla
    (``ConnectionResetError``, medido el 2026-12-22) y la segunda lo vuelve a arrancar: se reintenta una vez.

    ``send`` es el extremo de escritura de la tubería, que solo se pasa al hijo (en Windows es ``PipeConnection``, que
    para el tipado no es ``Connection``). Cualquier otro ``OSError`` (p. ej. sin descriptores libres) no se reintenta.
    """
    process = ctx.Process(target=_child, args=(send, target, kwargs), daemon=True)
    try:
        process.start()
    except ConnectionError, EOFError:
        if ctx.get_start_method() != "forkserver":
            raise
        logger.warning("El servidor forkserver de las tareas aisladas no responde: se vuelve a arrancar")
        process = ctx.Process(target=_child, args=(send, target, kwargs), daemon=True)
        process.start()
    return process


def run_isolated(target: str, kwargs: dict[str, Any], *, timeout: float) -> TaskResult:
    """Ejecuta ``módulo:función(**kwargs)`` en un subproceso y espera como mucho ``timeout`` segundos.

    La función debe ser importable a nivel de módulo y devolver tipos que se puedan enviar por la tubería.
    """
    ctx = _current()
    receive, send = multiprocessing.Pipe(duplex=False)
    start = time.monotonic()
    process = _start(ctx, send, target, kwargs)
    send.close()
    deadline = start + timeout
    try:
        # Sondeo corto: si el hijo muere sin responder (p. ej. un driver nativo que aborta), no se espera al timeout.
        while time.monotonic() < deadline:
            if receive.poll(0.1):
                payload: dict[str, Any] = receive.recv()
                if payload.get("ok"):
                    return TaskResult(value=payload.get("value"), error=None, duration_ms=_elapsed(start))
                code, exc_type, message = payload.get("error", ("unknown", "Unknown", None))
                msg = Msg.from_dict(message) if isinstance(message, dict) else None
                return TaskResult(value=None, error=TaskError(code, exc_type, msg), duration_ms=_elapsed(start))
            if not process.is_alive() and not receive.poll(0):
                return TaskResult(None, TaskError("unknown", "ProcessDied"), _elapsed(start))
        return TaskResult(None, TaskError("timeout", "TimeoutError"), _elapsed(start))
    except EOFError:
        return TaskResult(None, TaskError("unknown", "ProcessDied"), _elapsed(start))
    finally:
        receive.close()
        process.join(0.5)
        if process.is_alive():
            process.kill()
            process.join(2)
