"""Tareas aisladas de la API con ``forkserver`` y util_bbdd precargada, o ``spawn`` (ADR-002).

Las pruebas con ``forkserver`` corren en un intérprete limpio: el servidor es único por proceso, y su precarga la fija
quien lo arranca primero (aquí, ``test_worker_start_method.py`` necesita la de los jobs).
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.processes import has_forkserver
from app.domain.uploads.files import PARQUET_CHECK_PRELOAD
from app.integrations.util_bbdd import isolated

BACKEND = Path(__file__).resolve().parents[2]
TASKS = "tests.unit._isolated_tasks"


def _run_python(code: str) -> str:
    return subprocess.run(  # noqa: S603 (intérprete y código fijos del test)
        [sys.executable, "-c", code], cwd=BACKEND, capture_output=True, text=True, check=True, timeout=180
    ).stdout


@pytest.fixture
def unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(isolated, "_context", None)


@pytest.mark.usefixtures("unconfigured")
def test_spawn_until_the_api_configures_it() -> None:
    """Fuera de la API (en un job, en las pruebas) no se llama a ``configure``: *spawn*, como antes."""
    assert isolated.start_method() == "spawn"


@pytest.mark.usefixtures("unconfigured")
def test_spawn_is_kept_when_asked() -> None:
    assert isolated.configure("spawn") == "spawn" and isolated.start_method() == "spawn"


@pytest.mark.usefixtures("unconfigured")
@pytest.mark.skipif(has_forkserver(), reason="solo donde no hay forkserver (Windows)")
def test_without_forkserver_isolated_tasks_fall_back_to_spawn(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="app.integrations.util_bbdd.isolated"):
        method = isolated.configure("forkserver")

    assert method == "spawn" and "forkserver no está disponible" in caplog.text


def test_preloading_opens_no_threads_nor_database_engine() -> None:
    """Lo que precarga el servidor pasa a cada tarea con ``fork``: importar no debe abrir hilos ni crear el motor."""
    imports = "; ".join(f"import {module}" for module in (*isolated.ISOLATED_PRELOAD, *PARQUET_CHECK_PRELOAD))
    code = (
        f"{imports}; import threading; from app.db.session import get_engine; "
        "print(threading.active_count(), get_engine.cache_info().currsize)"
    )

    assert _run_python(code).split() == ["1", "0"]


@pytest.mark.skipif(not has_forkserver(), reason="forkserver solo existe en POSIX")
def test_forkserver_tasks_behave_like_spawn_ones() -> None:
    """Resultado, error público, timeout, hijo que muere y servidor que se reinicia tras matarlo, con ``forkserver``."""
    code = f"""
import json, os, signal
from multiprocessing import forkserver
from app.integrations.util_bbdd.isolated import configure, run_isolated

def run(name, timeout=60, **kwargs):
    r = run_isolated("{TASKS}:" + name, kwargs, timeout=timeout)
    e = r.error
    return [r.value, None if e is None else e.code, None if e is None else e.exc_type,
            None if e is None or e.message is None else e.message.key]

out = {{"method": configure("forkserver")}}
out["ok"] = run("preloaded")
out["public"] = run("public_error")
out["timeout"] = run("sleep", timeout=1, seconds=30)
out["died"] = run("die")
os.kill(forkserver._forkserver._forkserver_pid, signal.SIGKILL)
out["after_kill"] = run("preloaded")
print(json.dumps(out))
"""
    out = json.loads(_run_python(code).splitlines()[-1])

    assert out["method"] == "forkserver"
    assert out["ok"] == [True, None, None, None]  # util_bbdd ya importada: la trajo el servidor
    assert out["public"] == [None, "invalid_config", "PublicError", "connections.probe.invalid_config"]
    assert out["timeout"] == [None, "timeout", "TimeoutError", None]
    assert out["died"] == [None, "unknown", "ProcessDied", None]
    assert out["after_kill"] == [True, None, None, None]
