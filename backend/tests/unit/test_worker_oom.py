"""Memoria del worker (sesión 2026-12-22-worker-mem-limit): ``oom_kill`` del cgroup y ``oom_score_adj`` de los jobs."""

from __future__ import annotations

import time
from pathlib import Path

from app.core.config import Settings
from app.jobs.runner import OOM_SCORE_ADJ, raise_oom_score
from app.jobs.worker import OOM_CLAIM_WINDOW, Worker, oom_kills

EVENTS = "low 0\nhigh 0\nmax 12\noom {oom}\noom_kill {kill}\noom_group_kill 0\n"


def test_oom_kills_reads_the_counter(tmp_path: Path) -> None:
    events = tmp_path / "memory.events"
    events.write_text(EVENTS.format(oom=3, kill=2))

    assert oom_kills(events) == 2


def test_oom_kills_without_cgroup_v2_is_none(tmp_path: Path) -> None:
    assert oom_kills(tmp_path / "no-existe") is None
    (tmp_path / "raro").write_text("oom_kill x\n")
    assert oom_kills(tmp_path / "raro") is None


def test_new_oom_kill_is_claimed_once_and_expires(settings: Settings, tmp_path: Path) -> None:
    events = tmp_path / "memory.events"
    events.write_text(EVENTS.format(oom=0, kill=4))
    worker = Worker(settings)
    worker.oom_events = events
    worker._track_oom()  # línea base: lo que ya había no es de ningún hijo nuestro
    assert worker._claim_oom() is False

    events.write_text(EVENTS.format(oom=1, kill=5))
    worker._track_oom()
    assert worker._claim_oom() is True
    assert worker._claim_oom() is False  # un oom_kill, un hijo

    events.write_text(EVENTS.format(oom=2, kill=6))
    worker._track_oom()
    worker._oom_pending = [time.monotonic() - OOM_CLAIM_WINDOW - 1]  # visto hace demasiado
    assert worker._claim_oom() is False


def test_without_events_file_nothing_is_claimed(settings: Settings, tmp_path: Path) -> None:
    worker = Worker(settings)
    worker.oom_events = tmp_path / "no-existe"
    worker._track_oom()

    assert worker._claim_oom() is False


def test_raise_oom_score_writes_the_adjustment(tmp_path: Path) -> None:
    target = tmp_path / "oom_score_adj"
    target.write_text("0")

    assert raise_oom_score(target) is True
    assert target.read_text() == str(OOM_SCORE_ADJ)


def test_raise_oom_score_tolerates_platforms_without_it(tmp_path: Path) -> None:
    assert raise_oom_score(tmp_path / "no" / "existe") is False
