"""Puerta de salida de W-12 con el worker real: arranque de job y fugas de memoria.

Se ejecuta en la imagen ``backend-dev`` (Linux), un método por proceso (el servidor forkserver es único por proceso)::

    docker run --rm -v "<repo>/backend:/src/backend" -v "<esta carpeta>:/medir:ro" \\
        -e MEDIR_METODO=forkserver -e MEDIR_JOBS=200 util_bbdd_web:backend-dev \\
        uv run --frozen pytest -p tests.conftest /medir/test_medir_worker.py -s -q -p no:cacheprovider

Cada job es un ``noop`` de un paso sin espera: su duración (``started_at`` → ``finished_at``) es casi todo arranque
(importar o heredar los módulos, leer la BD, escribir ``run.json`` y cerrar el run). Cada ``MEDIR_CADA`` jobs se anota la
memoria (RSS) del worker y del servidor forkserver, y se cuentan los zombis.
"""

from __future__ import annotations

import os
import statistics
import time
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import Run
from app.jobs.worker import Worker
from tests.api.test_projects import new_project

METHOD = os.environ.get("MEDIR_METODO", "forkserver")
JOBS = int(os.environ.get("MEDIR_JOBS", "20"))
EVERY = int(os.environ.get("MEDIR_CADA", "20"))


def _rss_mb(pid: int) -> float:
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return 0.0


def _zombies(parent: int) -> int:
    count = 0
    for stat in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = stat.read_text().rsplit(")", 1)[1].split()
        except OSError:
            continue
        if fields[0] == "Z" and int(fields[1]) == parent:
            count += 1
    return count


def _forkserver_pid() -> int | None:
    from multiprocessing import forkserver

    return getattr(forkserver._forkserver, "_forkserver_pid", None)  # noqa: SLF001 (solo para medir)


def test_medir_worker(user_client: TestClient, settings: Settings, migrated: Settings, db: Session) -> None:
    project = new_project(user_client)
    worker = Worker(settings.model_copy(update={"worker_poll_seconds": 0.05, "worker_start_method": METHOD}))
    started = time.perf_counter()
    worker.start()
    print(f"\n[{METHOD}] arranque del worker: {time.perf_counter() - started:.2f} s", flush=True)
    durations: list[float] = []
    for index in range(1, JOBS + 1):
        response = user_client.post(
            f"/api/v1/projects/{project['id']}/runs",
            json={"operation": "noop", "params": {"steps": 1, "step_seconds": 0}},
        )
        assert response.status_code == 202, response.text
        run_id = response.json()["id"]
        deadline = time.monotonic() + 120
        while True:
            worker.tick()
            db.expire_all()
            run = db.get(Run, run_id)
            assert run is not None
            if run.status in ("succeeded", "failed", "cancelled"):
                break
            assert time.monotonic() < deadline, "el job no terminó"
            time.sleep(0.02)
        assert run.status == "succeeded", (run.error_code, run.error_message)
        assert run.started_at is not None and run.finished_at is not None
        durations.append((run.finished_at - run.started_at).total_seconds())
        if index % EVERY == 0 or index == 1:
            server = _forkserver_pid() if METHOD == "forkserver" else None
            server_rss = f"{_rss_mb(server):6.1f} MB" if server else "     —"
            print(
                f"[{METHOD}] job {index:4d}: duración {durations[-1]:.3f} s  worker {_rss_mb(os.getpid()):6.1f} MB"
                f"  forkserver {server_rss}  zombis {_zombies(os.getpid())}",
                flush=True,
            )
    worker.shutdown()
    print(
        f"[{METHOD}] {JOBS} jobs: primero {durations[0]:.3f} s, mediana {statistics.median(durations):.3f} s,"
        f" p90 {sorted(durations)[int(len(durations) * 0.9) - 1]:.3f} s",
        flush=True,
    )
