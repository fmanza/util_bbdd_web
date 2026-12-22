"""Ejecuciones programadas (M3): API, permisos y disparo desde el worker."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AuditEntry, Notification, ProjectMember, Run, RunPreset, RunSchedule, User, utcnow
from app.db.session import new_session
from app.domain.runs import schedules
from app.domain.runs.errors import TooManyRunsError
from app.domain.runs.schedules import GRACE, MAX_FAILURES, fire_due
from app.i18n import Msg
from app.jobs.worker import WORKER_CONTEXT, Worker
from tests.api.test_projects import login_as, new_project

DAILY = {"kind": "daily", "time": "03:00", "timezone": "Europe/Madrid"}


@pytest.fixture
def project(user_client: TestClient) -> dict[str, object]:
    return new_project(user_client)


def _url(project: dict[str, object], *parts: object) -> str:
    return "/".join([f"/api/v1/projects/{project['id']}/schedules", *map(str, parts)])


def _preset(client: TestClient, project: dict[str, object], name: str = "Diaria") -> int:
    response = client.post(
        f"/api/v1/projects/{project['id']}/presets",
        json={"name": name, "operation": "noop", "params": {"steps": 1, "step_seconds": 0}},
    )
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def _schedule(client: TestClient, project: dict[str, object], name: str = "Diaria") -> int:
    response = client.post(_url(project), json={"preset_id": _preset(client, project, name), "spec": DAILY})
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def _due(db: Session, schedule_id: int, *, late: timedelta = timedelta(seconds=1)) -> None:
    """La hora de ``schedule_id`` ya ha llegado (hace ``late``)."""
    db.execute(update(RunSchedule).where(RunSchedule.id == schedule_id).values(next_run_at=utcnow() - late))
    db.commit()


def _fire(db: Session, settings: Settings) -> list[str]:
    with new_session() as own:
        launched = fire_due(own, settings=settings, ctx=WORKER_CONTEXT)
    db.expire_all()
    return launched


def test_create_list_update_delete_and_audit(user_client: TestClient, project: dict[str, object], db: Session) -> None:
    preset_id = _preset(user_client, project)
    created = user_client.post(_url(project), json={"preset_id": preset_id, "spec": DAILY})
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["enabled"] is True and body["owner"] == "ana" and body["last_run_id"] is None
    assert body["spec"] == {**DAILY, "weekday": None, "day": None}
    assert datetime.fromisoformat(body["next_run_at"]) > utcnow()
    assert user_client.get(_url(project)).json() == [body]

    again = user_client.post(_url(project), json={"preset_id": preset_id, "spec": DAILY})
    assert again.status_code == 409 and again.json()["code"] == "schedule_conflict"

    weekly = {"kind": "weekly", "time": "08:15", "timezone": "UTC", "weekday": 4}
    changed = user_client.patch(_url(project, body["id"]), json={"spec": weekly})
    assert changed.status_code == 200, changed.text
    assert datetime.fromisoformat(changed.json()["next_run_at"]).strftime("%w %H:%M") == "5 08:15"
    off = user_client.patch(_url(project, body["id"]), json={"enabled": False}).json()
    assert off["enabled"] is False and off["next_run_at"] is None and off["spec"]["kind"] == "weekly"

    assert user_client.delete(_url(project, body["id"])).status_code == 204
    assert user_client.get(_url(project)).json() == []
    actions = db.scalars(select(AuditEntry.action).where(AuditEntry.action.like("project.schedule_%"))).all()
    assert sorted(actions) == [
        "project.schedule_create", "project.schedule_delete", "project.schedule_update", "project.schedule_update",
    ]  # fmt: skip


@pytest.mark.parametrize(
    "spec",
    [
        {**DAILY, "time": "24:00"},
        {**DAILY, "time": "3:00"},
        {**DAILY, "kind": "hourly"},
        {**DAILY, "timezone": "Marte/Olympus"},
        {**DAILY, "kind": "weekly"},
        {**DAILY, "kind": "monthly", "day": 32},
        {**DAILY, "day": 1},
    ],
)
def test_invalid_specs_are_rejected(
    user_client: TestClient, project: dict[str, object], spec: dict[str, object]
) -> None:
    response = user_client.post(_url(project), json={"preset_id": _preset(user_client, project), "spec": spec})
    assert response.status_code == 422, response.text


def test_an_empty_change_is_rejected_in_the_language_of_the_request(
    user_client: TestClient, project: dict[str, object]
) -> None:
    url = _url(project, _schedule(user_client, project))
    response = user_client.patch(url, json={}, headers={"Accept-Language": "en"})
    assert response.status_code == 422
    assert "Specify the frequency or whether it is enabled" in response.text


def test_permissions_and_isolation(
    user_client: TestClient, project: dict[str, object], make_user: Callable[..., User]
) -> None:
    schedule_id = _schedule(user_client, project)
    other = login_as(user_client, make_user, "luis")
    body = {"preset_id": 1, "spec": DAILY}
    assert other.get(_url(project)).status_code == 404

    foreign = new_project(other, "Ajeno")
    assert other.post(_url(foreign), json=body).status_code == 404  # ejecución guardada de otro proyecto
    assert other.patch(_url(foreign, schedule_id), json={"enabled": False}).status_code == 404
    assert other.delete(_url(foreign, schedule_id)).status_code == 404

    added = user_client.post(f"/api/v1/projects/{project['id']}/members", json={"username": "luis", "role": "viewer"})
    assert added.status_code in (200, 201), added.text
    assert len(other.get(_url(project)).json()) == 1
    assert other.post(_url(project), json=body).status_code == 403
    assert other.patch(_url(project, schedule_id), json={"enabled": False}).status_code == 403
    assert other.delete(_url(project, schedule_id)).status_code == 403


def test_worker_tick_launches_on_time_and_only_once(
    user_client: TestClient,
    project: dict[str, object],
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    schedule_id = _schedule(user_client, project)
    worker = Worker(settings)
    monkeypatch.setattr(worker, "claim", lambda: None)  # que la ejecución se quede en cola
    worker.tick()
    assert db.scalars(select(Run)).all() == []  # aún no es la hora

    _due(db, schedule_id)
    worker.tick()
    worker.tick()

    db.expire_all()
    run = db.scalars(select(Run)).one()
    assert (run.operation, run.status, run.schedule_name) == ("noop", "queued", "Diaria")
    assert run.user is not None and run.user.username == "ana"
    schedule = db.get_one(RunSchedule, schedule_id)
    assert schedule.last_run_id == run.id and schedule.next_run_at is not None and schedule.next_run_at > utcnow()
    details = db.scalars(select(AuditEntry).where(AuditEntry.action == "run.create")).one().details
    assert details["schedule_id"] == schedule_id and details["preset_id"] == schedule.preset_id
    assert user_client.get(f"/api/v1/runs/{run.id}").json()["schedule_name"] == "Diaria"


def test_two_workers_do_not_launch_the_same_shot(
    user_client: TestClient, project: dict[str, object], db: Session
) -> None:
    schedule_id = _schedule(user_client, project)
    _due(db, schedule_id)
    with new_session() as first, new_session() as second:
        seen_first, seen_second = first.get_one(RunSchedule, schedule_id), second.get_one(RunSchedule, schedule_id)
        assert schedules._claim(first, seen_first, utcnow()) is True
        assert schedules._claim(second, seen_second, utcnow()) is False


def test_previous_run_still_active_and_missed_shots_are_skipped(
    user_client: TestClient, project: dict[str, object], db: Session, settings: Settings
) -> None:
    schedule_id = _schedule(user_client, project)
    _due(db, schedule_id)
    [run_id] = _fire(db, settings)

    _due(db, schedule_id)
    assert _fire(db, settings) == []
    [row] = user_client.get(_url(project)).json()
    assert "seguía en marcha" in row["last_error"] and row["consecutive_failures"] == 0

    db.execute(update(Run).where(Run.id == run_id).values(status="succeeded"))
    _due(db, schedule_id, late=GRACE + timedelta(minutes=1))
    assert _fire(db, settings) == []
    [row] = user_client.get(_url(project)).json()
    assert "más de una hora" in row["last_error"] and row["enabled"] is True

    _due(db, schedule_id, late=GRACE - timedelta(minutes=5))  # un reinicio corto no pierde el lanzamiento
    assert len(_fire(db, settings)) == 1
    assert user_client.get(_url(project)).json()[0]["last_error"] is None


def test_a_full_queue_retries_without_counting_as_a_failure(
    user_client: TestClient, project: dict[str, object], db: Session, settings: Settings
) -> None:
    one_at_a_time = settings.model_copy(update={"max_queued_per_user": 1})
    first, second = _schedule(user_client, project, "Una"), _schedule(user_client, project, "Otra")
    _due(db, first, late=timedelta(seconds=9))
    _due(db, second)

    [run_id] = _fire(db, one_at_a_time)
    waiting = db.get_one(RunSchedule, second)
    assert "cola llena" in user_client.get(_url(project)).json()[0]["last_error"]
    assert waiting.next_run_at is not None and waiting.next_run_at < utcnow()  # sigue pendiente
    assert waiting.consecutive_failures == 0 and waiting.last_error is not None

    db.execute(update(Run).where(Run.id == run_id).values(status="succeeded"))
    db.commit()
    assert len(_fire(db, one_at_a_time)) == 1
    launched = db.get_one(RunSchedule, second)
    assert launched.last_error is None and launched.next_run_at is not None and launched.next_run_at > utcnow()


def test_waiting_for_the_queue_does_not_undo_a_change_made_meanwhile(
    user_client: TestClient,
    project: dict[str, object],
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    schedule_id = _schedule(user_client, project)
    _due(db, schedule_id)

    def full(*_: object, **__: object) -> Run:
        user_client.patch(_url(project, schedule_id), json={"enabled": False})  # justo tras reservar el disparo
        raise TooManyRunsError()

    monkeypatch.setattr(schedules, "_launch", full)
    assert _fire(db, settings) == []
    schedule = db.get_one(RunSchedule, schedule_id)
    assert schedule.enabled is False and schedule.next_run_at is None and schedule.last_error is None


def test_three_failures_disable_and_notify_the_owner(
    user_client: TestClient, project: dict[str, object], db: Session, settings: Settings
) -> None:
    schedule_id = _schedule(user_client, project)
    db.execute(update(RunPreset).values(params={"steps": -1}))  # dejó de ser válida
    for attempt in range(1, MAX_FAILURES + 1):
        _due(db, schedule_id)
        assert _fire(db, settings) == []
        [row] = user_client.get(_url(project)).json()
        assert row["consecutive_failures"] == attempt and row["last_error"]
        assert row["enabled"] is (attempt < MAX_FAILURES)

    assert row["next_run_at"] is None
    notice = db.scalars(select(Notification)).one()
    assert notice.kind == "schedule_disabled" and notice.params["preset_name"] == "Diaria"
    assert db.scalars(select(AuditEntry).where(AuditEntry.action == "project.schedule_disable")).one()

    row = user_client.patch(_url(project, schedule_id), json={"enabled": True}).json()
    assert row["enabled"] is True and row["consecutive_failures"] == 0 and row["last_error"] is None


@pytest.mark.parametrize("cause", ["inactive", "not_member", "viewer"])
def test_owner_permissions_are_checked_again_when_firing(
    user_client: TestClient, project: dict[str, object], db: Session, settings: Settings, user: User, cause: str
) -> None:
    schedule_id = _schedule(user_client, project)
    if cause == "inactive":
        db.execute(update(User).where(User.id == user.id).values(is_active=False))
    elif cause == "not_member":
        db.execute(delete(ProjectMember).where(ProjectMember.user_id == user.id))
    else:
        db.execute(update(ProjectMember).where(ProjectMember.user_id == user.id).values(role="viewer"))
    _due(db, schedule_id)

    assert _fire(db, settings) == []
    assert db.scalars(select(Run)).all() == []
    schedule = db.get_one(RunSchedule, schedule_id)
    assert schedule.consecutive_failures == 1 and schedule.last_error is not None
    # Lo lee cualquier miembro: nombra a quien la guardó, en vez de hablar de «tu rol» (F-2 de AUDIT_CODE_M3).
    reason = Msg.from_dict(schedule.last_error)
    assert reason.render("es").startswith("No se lanzó. «ana»")
    assert reason.render("en").startswith("It was not launched. ") and "“ana”" in reason.render("en")


def test_an_unexpected_failure_does_not_stop_the_others(
    user_client: TestClient,
    project: dict[str, object],
    db: Session,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken, healthy = _schedule(user_client, project, "Rota"), _schedule(user_client, project, "Sana")
    _due(db, broken, late=timedelta(seconds=9))
    _due(db, healthy)
    original = schedules._launch

    def launch(own: Session, schedule: RunSchedule, **kwargs: object) -> Run:
        if schedule.id == broken:
            raise RuntimeError("fallo interno con detalles")
        return original(own, schedule, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(schedules, "_launch", launch)

    assert len(_fire(db, settings)) == 1
    rows = {row["id"]: row for row in user_client.get(_url(project)).json()}
    assert (
        rows[broken]["last_error"] == "No se lanzó. Fallo inesperado del servicio."
        and rows[broken]["consecutive_failures"] == 1
    )
    assert rows[healthy]["last_run_id"]


def test_another_editor_takes_over_and_preset_deletion_removes_it(
    user_client: TestClient, project: dict[str, object], db: Session, make_user: Callable[..., User]
) -> None:
    schedule_id = _schedule(user_client, project)
    other = login_as(user_client, make_user, "luis")
    user_client.post(f"/api/v1/projects/{project['id']}/members", json={"username": "luis", "role": "editor"})

    row = other.patch(_url(project, schedule_id), json={"enabled": True}).json()
    assert row["owner"] == "luis"
    preset_url = f"/api/v1/projects/{project['id']}/presets/{row['preset_id']}"
    assert user_client.delete(preset_url).status_code == 204
    assert db.scalars(select(RunSchedule)).all() == []
