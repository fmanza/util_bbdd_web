"""Memoria de los jobs leída de ``/proc`` (tope de memoria por job, ADR-018).

El worker lee una vez por vuelta la tabla de procesos (``/proc/<pid>/stat``: padre de cada proceso) y suma el RSS
(``/proc/<pid>/statm``) de cada job y de sus descendientes (procesos ``dot``, tareas aisladas). Sin ``/proc``
(Windows) no hay medida y el tope no se aplica.

No se usa ``resource.setrlimit``: con numpy y pyarrow aborta o termina en *segfault* (S-4 de la sesión
``2026-12-22-security-parquet-paginas``). El RSS cuenta entera la memoria compartida con el servidor ``forkserver``
(unos 66 MB de precarga en un job de 103 MB de RSS y 37 MB de PSS, medido el 2026-12-22): sobrestima un poco, nunca
infravalora.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

PROC: Final = Path("/proc")
MB: Final = 1024 * 1024


def supported(proc: Path = PROC) -> bool:
    """Si se puede medir la memoria de los procesos (Linux con ``/proc``)."""
    return (proc / "self" / "statm").is_file()


def _page_size() -> int:
    sysconf = getattr(os, "sysconf", None)  # sin sysconf (Windows) tampoco hay /proc: no se llega a medir
    try:
        return int(sysconf("SC_PAGE_SIZE")) if sysconf is not None else 4096
    except ValueError, OSError:
        return 4096


@dataclass(frozen=True)
class ProcessTable:
    """Foto de los procesos: padre de cada uno."""

    parents: dict[int, int]
    proc: Path = PROC

    @classmethod
    def read(cls, proc: Path = PROC) -> ProcessTable | None:
        """Lee ``/proc``; ``None`` si no se puede medir. Un proceso que termina durante la lectura se omite."""
        if not supported(proc):
            return None
        parents: dict[int, int] = {}
        for entry in proc.iterdir():
            if not entry.name.isdigit():
                continue
            try:
                stat = (entry / "stat").read_text(encoding="ascii", errors="replace")
            except OSError:
                continue
            # «pid (comm) state ppid …»: comm puede llevar espacios y paréntesis, así que se corta en el último «)».
            fields = stat.rpartition(")")[2].split()
            if len(fields) >= 2 and fields[1].isdigit():
                parents[int(entry.name)] = int(fields[1])
        return cls(parents, proc)

    def descendants(self, pid: int) -> list[int]:
        """Descendientes de ``pid`` (sin incluirlo), de padres a hijos."""
        children: dict[int, list[int]] = {}
        for child, parent in self.parents.items():
            children.setdefault(parent, []).append(child)
        found: list[int] = []
        pending = list(children.get(pid, ()))
        while pending:
            current = pending.pop(0)
            if current in found or current == pid:
                continue
            found.append(current)
            pending.extend(children.get(current, ()))
        return found

    def rss_bytes(self, pids: Iterator[int] | list[int]) -> int:
        """RSS sumado de ``pids``; un proceso que ya terminó cuenta 0."""
        total = 0
        page = _page_size()
        for pid in pids:
            try:
                fields = (self.proc / str(pid) / "statm").read_text(encoding="ascii").split()
            except OSError:
                continue
            if len(fields) >= 2 and fields[1].isdigit():
                total += int(fields[1]) * page
        return total

    def tree_rss_bytes(self, pid: int) -> tuple[int, list[int]]:
        """RSS de ``pid`` y de sus descendientes, y la lista de descendientes."""
        descendants = self.descendants(pid)
        return self.rss_bytes([pid, *descendants]), descendants
