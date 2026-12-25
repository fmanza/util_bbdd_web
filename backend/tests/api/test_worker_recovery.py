"""El worker ante fallos pasajeros de ``config.db`` y ejecuciones huérfanas (sin lanzar subprocesos)."""

from __future__ import annotations

import logging
import threading
import time
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import Run, utcnow
from app.i18n import Msg
from app.jobs import queue
from app.jobs import worker as worker_module
from app.jobs.worker import Worker, _Child
from tests.api.test_projects import new_project
from tests.api.test_runs import launch


class FakeProcess:
    """Proceso de un job: ``terminate`` lo para; ``exitcode`` negativo, muerto por una señal."""

    pid = None

    def __init__(self, *, alive: bool = True, exitcode: int = -9) -> None:
        self.alive, self.exitcode = alive, exitcode

    def is_alive(self) -> bool:
        return self.alive

    def terminate(self) -> None:
        self.alive = False

    kill = terminate

    def join(self, timeout: float | None = None) -> None:
        assert not self.alive


def locked() -> OperationalError:
    return OperationalError("UPDATE runs", {"secreto": "no-debe-salir"}, Exception("database is locked"))


@pytest.fixture
def worker(settings: Settings, migrated: Settings) -> Worker:
    w = Worker(settings.model_copy(update={"worker_poll_seconds": 0.01}))
    w.oom_events = Path("no-existe")
    return w


@pytest.fixture
def run_id(user_client: TestClient) -> str:
    return str(launch(user_client, new_project(user_client)["id"])["id"])


def running(db: Session, run_id: str, worker_id: str, *, beat: timedelta = timedelta(0)) -> None:
    values = {"status": "running", "worker_id": worker_id, "heartbeat_at": utcnow() - beat}
    db.execute(update(Run).where(Run.id == run_id).values(**values))
    db.commit()


def outcome(db: Session, run_id: str) -> tuple[str, str | None]:
    db.expire_all()
    run = db.get(Run, run_id)
    assert run is not None
    return run.status, run.error_code


def fail_once(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """``finalize_run`` falla la primera vez como con ``config.db`` bloqueada."""
    real, calls = worker_module.finalize_run, []

    def flaky(run_id: str, status: str, **kwargs: object) -> bool:
        calls.append(run_id)
        if len(calls) == 1:
            raise locked()
        return real(run_id, status, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(worker_module, "finalize_run", flaky)
    return calls


def test_locked_database_does_not_stop_the_worker(
    worker: Worker, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    stop, real, beats = threading.Event(), queue.heartbeat, []

    def heartbeat(*args: object) -> None:
        beats.append(args)
        if len(beats) == 1:
            raise locked()
        stop.set()
        real(*args)  # type: ignore[arg-type]

    monkeypatch.setattr(worker_module.queue, "heartbeat", heartbeat)
    with caplog.at_level(logging.ERROR):
        worker.run_forever(stop)

    assert len(beats) == 2
    record = next(r for r in caplog.records if "se reintenta" in r.message)
    assert record.reason == "database is locked"  # type: ignore[attr-defined]
    assert "no-debe-salir" not in caplog.text


def test_other_errors_still_stop_the_worker(worker: Worker, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker, "tick", lambda: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        worker.run_forever(threading.Event())


def test_stopped_job_keeps_its_reason_when_the_database_fails(
    worker: Worker, db: Session, run_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    running(db, run_id, worker.id)
    worker.children[run_id] = _Child(process=FakeProcess(), started=time.monotonic())  # type: ignore[arg-type]
    calls = fail_once(monkeypatch)

    with pytest.raises(OperationalError):
        worker._stop_child(run_id, "failed", "job_timeout", Msg("jobs.interrupted"))
    assert list(worker.children) == [run_id]
    worker.reap()

    assert worker.children == {} and len(calls) == 2
    assert outcome(db, run_id) == ("failed", "job_timeout")


def test_dead_job_is_closed_on_the_next_tick_with_its_reason(
    worker: Worker, db: Session, run_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    running(db, run_id, worker.id)
    process = FakeProcess(alive=False)
    worker.children[run_id] = _Child(process=process, started=time.monotonic())  # type: ignore[arg-type]
    worker._oom_pending = [time.monotonic()]
    fail_once(monkeypatch)

    with pytest.raises(OperationalError):
        worker.reap()
    worker.reap()  # el ``oom_kill`` ya se atribuyó en la vuelta fallida

    assert worker.children == {}
    assert outcome(db, run_id) == ("failed", "out_of_memory")


def test_shutdown_stops_every_job_even_if_the_database_fails(
    worker: Worker, user_client: TestClient, db: Session, run_id: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = str(launch(user_client, new_project(user_client, "Otro")["id"])["id"])
    processes = {key: FakeProcess() for key in (run_id, other)}
    for key, process in processes.items():
        running(db, key, worker.id)
        worker.children[key] = _Child(process=process, started=time.monotonic())  # type: ignore[arg-type]
    fail_once(monkeypatch)

    worker.shutdown()

    assert not any(process.alive for process in processes.values())
    assert outcome(db, other) == ("failed", "interrupted")


@pytest.mark.parametrize(
    ("own", "beat_minutes", "expected"),
    [
        (False, 10, ("failed", "interrupted")),
        (False, 2, ("running", None)),  # otro worker vivo puede ir retrasado
        (True, 10, ("failed", "interrupted")),  # reclamado y sin proceso
    ],
)
def test_orphans_are_closed_while_the_worker_runs(
    worker: Worker, db: Session, run_id: str, own: bool, beat_minutes: int, expected: tuple[str, str | None]
) -> None:
    running(db, run_id, worker.id if own else "antiguo", beat=timedelta(minutes=beat_minutes))
    worker._last_orphans = time.monotonic() - worker_module.ORPHANS_INTERVAL

    worker.tick()

    assert outcome(db, run_id) == expected


def test_own_running_job_is_never_an_orphan(worker: Worker, db: Session, run_id: str) -> None:
    running(db, run_id, worker.id, beat=timedelta(hours=1))
    worker.children[run_id] = _Child(process=FakeProcess(), started=time.monotonic())  # type: ignore[arg-type]

    assert worker.recover_orphans(timedelta(minutes=5)) == []


def test_orphans_are_checked_once_per_interval(worker: Worker, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[timedelta] = []
    monkeypatch.setattr(worker, "recover_orphans", calls.append)

    worker._last_orphans = time.monotonic()
    worker.orphans()
    assert calls == []
    worker._last_orphans -= worker_module.ORPHANS_INTERVAL
    worker.orphans()
    assert calls == [worker_module.ORPHANS_STALE_AFTER]
