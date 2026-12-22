"""Tope de memoria por job (ADR-018): lectura de ``/proc`` y parada en el worker, con un ``/proc`` falso."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.core import memory
from app.core.config import Settings
from app.jobs import worker as worker_module

PAGE = 4096
MB_PAGES = memory.MB // PAGE


def _proc(tmp_path: Path, processes: dict[int, tuple[int, int, str]]) -> Path:
    """``/proc`` falso: ``{pid: (ppid, páginas_rss, comm)}``."""
    proc = tmp_path / "proc"
    (proc / "self").mkdir(parents=True)
    (proc / "self" / "statm").write_text("1 1 0 0 0 0 0\n", encoding="ascii")
    (proc / "sys").mkdir()  # entradas que no son procesos se ignoran
    for pid, (ppid, pages, comm) in processes.items():
        folder = proc / str(pid)
        folder.mkdir()
        (folder / "stat").write_text(f"{pid} ({comm}) S {ppid} {pid} {pid} 0 -1\n", encoding="ascii")
        (folder / "statm").write_text(f"{pages * 2} {pages} 10 1 0 5 0\n", encoding="ascii")
    return proc


@pytest.fixture(autouse=True)
def _page_size(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(memory, "_page_size", lambda: PAGE)


def test_tree_rss_sums_the_job_and_all_its_descendants(tmp_path: Path) -> None:
    proc = _proc(
        tmp_path,
        {
            1: (0, 100, "worker"),
            10: (1, 50 * MB_PAGES, "job-01"),
            11: (10, 30 * MB_PAGES, "dot"),
            12: (11, 5 * MB_PAGES, "dot (hijo) raro)"),  # comm con espacios y paréntesis
            20: (1, 999 * MB_PAGES, "otro job"),
        },
    )
    table = memory.ProcessTable.read(proc)
    assert table is not None
    rss, descendants = table.tree_rss_bytes(10)
    assert rss == 85 * memory.MB
    assert descendants == [11, 12]


def test_a_process_that_ends_during_the_read_counts_zero(tmp_path: Path) -> None:
    proc = _proc(tmp_path, {10: (1, MB_PAGES, "job"), 11: (10, MB_PAGES, "dot")})
    table = memory.ProcessTable.read(proc)
    assert table is not None
    (proc / "11" / "statm").unlink()
    assert table.tree_rss_bytes(10) == (memory.MB, [11])
    assert table.tree_rss_bytes(99) == (0, [])  # el job ya terminó


def test_without_proc_there_is_no_measurement(tmp_path: Path) -> None:
    assert not memory.supported(tmp_path)
    assert memory.ProcessTable.read(tmp_path) is None


class _Process:
    def __init__(self, pid: int) -> None:
        self.pid = pid

    def is_alive(self) -> bool:
        return True


def _worker(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, children: dict[str, Any], proc: Path | None
) -> tuple[Any, list[Any]]:
    stopped: list[Any] = []
    w: Any = worker_module.Worker.__new__(worker_module.Worker)
    w.settings = settings
    w.children = children
    w.id = "worker-test"
    w._memory_warned = False
    w._track_progress = lambda *_: True
    w._limits = lambda _now: settings
    monkeypatch.setattr(worker_module.Worker, "_progress_text", staticmethod(lambda _run_id: "Tabla 3 de 10"))
    original = memory.ProcessTable.read
    monkeypatch.setattr(memory.ProcessTable, "read", staticmethod(lambda *_: original(proc) if proc else None))
    w._stop_child = lambda run_id, status, code, message, kill=None: (
        stopped.append((run_id, status, code, message, kill)) or w.children.pop(run_id)
    )
    return w, stopped


def _child(pid: int, operation: str = "documentation") -> Any:
    return worker_module._Child(process=_Process(pid), started=0.0, operation=operation)  # type: ignore[arg-type]


def test_worker_stops_the_job_over_the_memory_limit_and_its_descendants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    proc = _proc(
        tmp_path,
        {10: (1, 200 * MB_PAGES, "job-a"), 11: (10, 400 * MB_PAGES, "dot"), 20: (1, 300 * MB_PAGES, "job-b")},
    )
    settings = Settings(job_memory_limit_mb=512, job_idle_timeout_seconds=0)
    w, stopped = _worker(monkeypatch, settings, {"big": _child(10), "small": _child(20)}, proc)
    monkeypatch.setattr(worker_module.time, "monotonic", lambda: 10.0)

    w._enforce_limits()

    assert [(run_id, code, kill) for run_id, _, code, _, kill in stopped] == [("big", "job_memory_limit", [11])]
    message = stopped[0][3]
    assert message.render("es").startswith("Superó la memoria máxima por ejecución (512 MB; usaba 600 MB).")
    assert "Último progreso: Tabla 3 de 10" in message.render("es")
    assert "Exceeded the maximum memory per run (512 MB" in message.render("en")
    assert w.children["small"].peak_rss == 300 * memory.MB


def test_without_limit_the_worker_only_records_the_peak(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    proc = _proc(tmp_path, {10: (1, 9000 * MB_PAGES, "job")})
    w, stopped = _worker(monkeypatch, Settings(job_idle_timeout_seconds=0), {"run": _child(10)}, proc)
    monkeypatch.setattr(worker_module.time, "monotonic", lambda: 10.0)

    w._enforce_limits()

    assert stopped == []
    assert w.children["run"].peak_rss == 9000 * memory.MB


def test_without_proc_the_limit_is_not_applied_and_warns_once(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    settings = Settings(job_memory_limit_mb=256, job_idle_timeout_seconds=0)
    w, stopped = _worker(monkeypatch, settings, {"run": _child(10)}, None)
    monkeypatch.setattr(worker_module.time, "monotonic", lambda: 10.0)

    w._enforce_limits()
    w._enforce_limits()

    assert stopped == []
    assert [r.message for r in caplog.records].count("Sin /proc: el tope de memoria por job no se aplica") == 1


def test_worker_concurrency_comes_from_the_effective_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bajar la concurrencia desde la web no reclama más jobs (ni mata los que corren)."""
    w: Any = worker_module.Worker.__new__(worker_module.Worker)
    w.settings = Settings(worker_concurrency=8)
    w.children = {"a": _child(10), "b": _child(11)}
    w._limits = lambda _now: Settings(worker_concurrency=2)
    claimed: list[str] = []
    monkeypatch.setattr(worker_module.queue, "claim_next", lambda *_: claimed.append("x") or None)

    w.claim()

    assert claimed == []
    assert set(w.children) == {"a", "b"}
