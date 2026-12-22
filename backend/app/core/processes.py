"""Contextos de ``multiprocessing`` del worker (jobs) y de la API (tareas aisladas): ``forkserver`` o ``spawn`` (ADR-002).

Con ``forkserver``, un servidor importa una vez los módulos de ``preload`` y hace ``fork`` de sí mismo para cada hijo:
el hijo arranca con ellos ya importados. El servidor es único por proceso y su precarga la fija quien lo arranca primero.
Donde no hay ``forkserver`` (Windows) se usa ``spawn``.

En la API lo arranca ``isolated.configure`` con ``ISOLATED_PRELOAD``: otra parte del proceso de la API que pida
``forkserver`` se queda con esa precarga, aunque pase otra. Lo que necesite precargado lo pasa ``main.py`` en
``extra_preload`` (como la validación de Parquet de la subida, ``PARQUET_CHECK_PRELOAD``).
"""

from __future__ import annotations

import multiprocessing
from collections.abc import Callable, Sequence
from multiprocessing.process import BaseProcess
from typing import Protocol, cast


class Processes(Protocol):
    """Lo que se usa de un contexto de ``multiprocessing`` (``BaseContext`` no declara ``Process``)."""

    def Process(  # noqa: N802
        self, *, target: Callable[..., object], args: tuple[object, ...], name: str | None = None,
        daemon: bool | None = None,
    ) -> BaseProcess: ...  # fmt: skip

    def get_start_method(self, allow_none: bool = False) -> str: ...


def has_forkserver() -> bool:
    """Si la plataforma tiene ``forkserver`` (POSIX; no Windows)."""
    return "forkserver" in multiprocessing.get_all_start_methods()


def process_context(method: str, preload: Sequence[str] = ()) -> Processes:
    """Contexto ``forkserver`` con ``preload``, o ``spawn`` si se pide o si la plataforma no tiene ``forkserver``.

    Quien lo use comprueba ``get_start_method()`` para avisar de la vuelta a ``spawn``.
    """
    if method == "forkserver" and not has_forkserver():
        method = "spawn"
    ctx = multiprocessing.get_context(method)
    if method == "forkserver":
        ctx.set_forkserver_preload(list(preload))
    return cast(Processes, ctx)


def start_forkserver() -> None:
    """Arranca ya el servidor ``forkserver`` (su precarga sigue en segundo plano; un hijo que llegue antes la espera)."""
    from multiprocessing import forkserver

    forkserver.ensure_running()


__all__ = ["Processes", "has_forkserver", "process_context", "start_forkserver"]
