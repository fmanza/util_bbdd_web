"""W-12: el worker arranca los jobs con ``forkserver`` y precarga (o ``spawn`` donde no hay ``forkserver``)."""

from __future__ import annotations

import logging
import multiprocessing
import subprocess
import sys
from multiprocessing.connection import Connection
from pathlib import Path

import pytest

from app.jobs.worker import JOB_PRELOAD, job_context

BACKEND = Path(__file__).resolve().parents[2]
HAS_FORKSERVER = "forkserver" in multiprocessing.get_all_start_methods()


def test_spawn_is_kept_when_asked() -> None:
    assert job_context("spawn").get_start_method() == "spawn"


@pytest.mark.skipif(HAS_FORKSERVER, reason="solo donde no hay forkserver (Windows)")
def test_without_forkserver_the_worker_falls_back_to_spawn(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="app.jobs.worker"):
        ctx = job_context("forkserver")

    assert ctx.get_start_method() == "spawn" and "forkserver no está disponible" in caplog.text


def test_preloading_the_job_modules_opens_no_threads_nor_database_engine() -> None:
    """Lo que precarga el servidor ``forkserver`` pasa a todos los jobs con ``fork``: importar no debe abrir hilos ni
    crear el motor de SQLAlchemy (``get_engine`` es perezoso). Se comprueba en un intérprete limpio."""
    imports = "; ".join(f"import {module}" for module in JOB_PRELOAD)
    code = (
        f"{imports}; import threading; from app.db.session import get_engine; "
        "print(threading.active_count(), get_engine.cache_info().currsize)"
    )

    output = subprocess.run(  # noqa: S603 (intérprete y código fijos del test)
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, check=True, timeout=120
    ).stdout.split()

    assert output == ["1", "0"]


def _report_preloaded(conn: Connection) -> None:
    """En el hijo: si las operaciones ya estaban importadas al empezar (las trajo el servidor ``forkserver``)."""
    conn.send(all(module in sys.modules for module in JOB_PRELOAD))
    conn.close()


@pytest.mark.skipif(not HAS_FORKSERVER, reason="forkserver solo existe en POSIX")
def test_forkserver_children_start_with_the_job_modules_already_imported() -> None:
    ctx = job_context("forkserver")
    receiver, sender = multiprocessing.Pipe(duplex=False)

    process = ctx.Process(target=_report_preloaded, args=(sender,), name="job-preload")
    process.start()
    preloaded = receiver.recv() if receiver.poll(120) else None
    process.join(30)

    assert ctx.get_start_method() == "forkserver" and preloaded is True and process.exitcode == 0
