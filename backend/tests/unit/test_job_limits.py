"""Límites de tiempo de las ejecuciones (ADR-017): por operación, por inactividad y su mensaje."""

from __future__ import annotations

from typing import Any

import pytest

from app.core.config import Settings
from app.domain.runs.limits import format_duration, idle_timeout, job_timeout
from app.domain.runs.operations import LONG_JOB_TIMEOUT
from app.jobs import worker as worker_module


def test_timeout_precedence_override_catalog_global() -> None:
    settings = Settings(job_timeout_seconds=600, job_timeout_overrides={"compare": 120})
    assert job_timeout("noop", settings) == 600  # sin límite propio: el global
    assert job_timeout("relationship_graph", settings) == LONG_JOB_TIMEOUT  # el del catálogo
    assert job_timeout("compare", settings) == 120  # la variable manda
    assert job_timeout("operacion_retirada", settings) == 600
    # W-05: el volcado y la carga escalan con el volumen, como la documentación y los grafos
    assert job_timeout("dump_apply", settings) == job_timeout("bulk_apply", settings) == LONG_JOB_TIMEOUT
    assert job_timeout("dump_preview", settings) == job_timeout("bulk_preview", settings) == 600


def test_override_out_of_range_is_rejected() -> None:
    with pytest.raises(ValueError):
        Settings(job_timeout_overrides={"relationship_graph": 0})


def test_idle_timeout_only_for_operations_that_report_object_by_object() -> None:
    settings = Settings(job_idle_timeout_seconds=900)
    assert idle_timeout("relationship_graph", settings) == 900
    assert idle_timeout("documentation", settings) is None
    assert idle_timeout("dump_apply", settings) is None
    assert idle_timeout("relationship_graph", Settings(job_idle_timeout_seconds=0)) is None


@pytest.mark.parametrize(
    ("seconds", "text"),
    [(21600, "6 h"), (5400, "1 h 30 min"), (1800, "30 min"), (90, "1 min 30 s"), (50, "50 s")],
)
def test_format_duration(seconds: int, text: str) -> None:
    assert format_duration(seconds) == text


class _Process:
    pid: int | None = None  # sin pid: el tope de memoria no lo mide

    def is_alive(self) -> bool:
        return True


def _worker(monkeypatch: pytest.MonkeyPatch, settings: Settings, children: dict[str, Any]) -> tuple[Any, list[Any]]:
    stopped: list[Any] = []
    w: Any = worker_module.Worker.__new__(worker_module.Worker)
    w.settings = settings
    w.children = children
    w._track_progress = lambda *_: True
    w._limits = lambda _now: settings
    monkeypatch.setattr(worker_module.Worker, "_progress_text", staticmethod(lambda _run_id: "Grafos: 1200 de 3300"))
    w._memory_warned = False
    w.id = "worker-test"
    w._stop_child = lambda run_id, status, code, message, kill=None: (
        stopped.append((run_id, status, code, message)) or (w.children.pop(run_id))
    )
    return w, stopped


def test_worker_stops_an_idle_graph_but_not_one_that_progresses(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(job_idle_timeout_seconds=900)
    idle = worker_module._Child(process=_Process(), started=0.0, operation="relationship_graph")  # type: ignore[arg-type]
    busy = worker_module._Child(process=_Process(), started=0.0, operation="relationship_graph")  # type: ignore[arg-type]
    busy.progress_at = 950.0
    doc = worker_module._Child(process=_Process(), started=0.0, operation="documentation")  # type: ignore[arg-type]
    w, stopped = _worker(monkeypatch, settings, {"idle": idle, "busy": busy, "doc": doc})
    monkeypatch.setattr(worker_module.time, "monotonic", lambda: 1000.0)

    w._enforce_limits()

    assert [(run_id, code) for run_id, _, code, _ in stopped] == [("idle", "job_idle_timeout")]
    message = stopped[0][3]
    assert message.render("es").startswith("Se detuvo tras 15 min sin progreso. Último progreso: Grafos: 1200 de 3300.")
    assert "Stopped after 15 min without progress" in message.render("en")


def test_worker_applies_the_operation_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(job_timeout_seconds=60, job_idle_timeout_seconds=0)
    graph = worker_module._Child(process=_Process(), started=0.0, operation="relationship_graph")  # type: ignore[arg-type]
    noop = worker_module._Child(process=_Process(), started=0.0, operation="noop")  # type: ignore[arg-type]
    w, stopped = _worker(monkeypatch, settings, {"graph": graph, "noop": noop})
    monkeypatch.setattr(worker_module.time, "monotonic", lambda: 3600.0)

    w._enforce_limits()

    assert [(run_id, code) for run_id, _, code, _ in stopped] == [("noop", "job_timeout")]  # el grafo tiene 6 h
    assert "Superó el tiempo máximo de esta operación (1 min)" in stopped[0][3].render("es")
    assert "Los ficheros generados hasta entonces se conservan" in stopped[0][3].render("es")


def test_a_progress_read_failure_neither_stops_the_worker_nor_an_idle_graph(monkeypatch: pytest.MonkeyPatch) -> None:
    """AUDIT_CODE E2: si la BD falla al leer el progreso, no sale la excepción de ``tick`` y no se juzga la inactividad."""
    settings = Settings(job_idle_timeout_seconds=900)
    graph = worker_module._Child(process=_Process(), started=0.0, operation="relationship_graph")  # type: ignore[arg-type]
    w, stopped = _worker(monkeypatch, settings, {"graph": graph})
    del w._track_progress  # el de verdad, con la sesión rota

    def broken_session() -> Any:
        raise RuntimeError("database is locked")

    monkeypatch.setattr(worker_module, "new_session", broken_session)
    monkeypatch.setattr(worker_module.time, "monotonic", lambda: 1000.0)

    w._enforce_limits()

    assert stopped == []
