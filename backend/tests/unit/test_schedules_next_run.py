"""Cálculo del siguiente disparo de una programación (M3): periodos, meses cortos y cambios de hora."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.domain.runs.errors import ScheduleSpecError
from app.domain.runs.schedules import Spec, check_spec, next_run

MADRID = "Europe/Madrid"


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=UTC)


@pytest.mark.parametrize(
    ("spec", "after", "expected"),
    [
        (Spec("daily", "03:00", MADRID), "2026-12-22T01:59", "2026-12-22T02:00"),
        (Spec("daily", "03:00", MADRID), "2026-12-22T02:00", "2026-12-23T02:00"),  # estrictamente posterior
        (Spec("daily", "00:30", "Pacific/Auckland"), "2026-12-22T12:00", "2026-12-23T11:30"),  # ya es otro día allí
        (Spec("weekly", "08:00", MADRID, weekday=0), "2026-12-22T00:00", "2026-12-28T07:00"),
        (Spec("weekly", "08:00", MADRID, weekday=1), "2026-12-22T06:00", "2026-12-22T07:00"),
        (Spec("weekly", "08:00", MADRID, weekday=1), "2026-12-22T07:00", "2026-12-29T07:00"),
        (Spec("monthly", "08:00", "UTC", day=1), "2026-12-22T00:00", "2027-01-01T08:00"),
        (Spec("monthly", "08:00", "UTC", day=31), "2027-01-31T08:00", "2027-02-28T08:00"),
        (Spec("monthly", "08:00", "UTC", day=31), "2028-01-31T08:00", "2028-02-29T08:00"),
        (Spec("monthly", "08:00", "UTC", day=31), "2027-02-28T08:00", "2027-03-31T08:00"),
        # 2027-03-28: de 02:00 a 03:00 no existe; 02:30 se lanza a las 03:30 locales (01:30 UTC).
        (Spec("daily", "02:30", MADRID), "2027-03-27T12:00", "2027-03-28T01:30"),
        (Spec("daily", "02:30", MADRID), "2027-03-28T01:30", "2027-03-29T00:30"),
        # 2027-10-31: 02:30 ocurre dos veces; solo la primera (00:30 UTC).
        (Spec("daily", "02:30", MADRID), "2027-10-30T12:00", "2027-10-31T00:30"),
        (Spec("daily", "02:30", MADRID), "2027-10-31T00:30", "2027-11-01T01:30"),
    ],
)
def test_next_run(spec: Spec, after: str, expected: str) -> None:
    assert next_run(spec, _utc(after)) == _utc(expected)


@pytest.mark.parametrize(
    "spec",
    [
        Spec("daily", "03:00", "Europa/Madrid"),
        Spec("daily", "03:00", MADRID, weekday=1),
        Spec("daily", "03:00", MADRID, day=1),
        Spec("weekly", "03:00", MADRID),
        Spec("weekly", "03:00", MADRID, weekday=1, day=1),
        Spec("monthly", "03:00", MADRID),
    ],
)
def test_incoherent_specs_are_rejected(spec: Spec) -> None:
    with pytest.raises(ScheduleSpecError):
        check_spec(spec)
