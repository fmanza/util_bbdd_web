"""Notificaciones al terminar una ejecución (M5): preferencia, aviso, lectura, aislamiento, sesión pasiva y purga."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db.models import Notification, Run, User, UserSession, utcnow
from app.domain import notifications
from app.domain.notifications import LONG_RUN, purge_old, wants
from app.jobs.runner import finalize_run
from app.jobs.worker import Worker
from tests.api.test_projects import login_as, new_project
from tests.api.test_runs import launch, wait_for, worker  # noqa: F401 (fixture)

ME = "/api/v1/auth/me"
NOTIFICATIONS = f"{ME}/notifications"


def _set_preference(client: TestClient, value: str) -> None:
    response = client.patch(f"{ME}/preferences", json={"notify_runs": value})
    assert response.status_code == 200, response.text
    assert response.json()["notify_runs"] == value


def test_preference_defaults_to_long_and_validates(user_client: TestClient) -> None:
    assert user_client.get(ME).json()["notify_runs"] == "long"
    _set_preference(user_client, "all")
    assert user_client.patch(f"{ME}/preferences", json={"notify_runs": "siempre"}).status_code == 422


def test_finished_run_notifies_its_launcher(
    user_client: TestClient,
    worker: Worker,  # noqa: F811
    db: Session,
) -> None:
    _set_preference(user_client, "all")
    project = new_project(user_client)
    run_id = str(launch(user_client, project["id"], steps=1, step_seconds=0)["id"])
    assert wait_for(worker, db, run_id).status == "succeeded"

    assert user_client.get(f"{NOTIFICATIONS}/count").json() == {"unread": 1}
    page = user_client.get(NOTIFICATIONS).json()
    assert page["total"] == 1 and page["unread"] == 1
    item = page["items"][0]
    assert item["kind"] == "run_finished" and item["run_id"] == run_id and item["read_at"] is None
    assert item["params"] == {
        "operation": "noop",
        "project_id": project["id"],
        "project_name": project["name"],
        "status": "succeeded",
        "error_code": None,
        "duration_seconds": item["params"]["duration_seconds"],
    }

    read = user_client.post(f"{NOTIFICATIONS}/read", json={"ids": [item["id"]]})
    assert read.status_code == 200 and read.json() == {"unread": 0}
    assert user_client.get(NOTIFICATIONS, params={"unread": True}).json()["total"] == 0


def test_long_preference_skips_short_successes_but_not_failures(
    user_client: TestClient,
    worker: Worker,  # noqa: F811
    db: Session,
) -> None:
    project = new_project(user_client)
    ok = str(launch(user_client, project["id"], steps=1, step_seconds=0)["id"])
    failed = str(launch(user_client, project["id"], steps=1, step_seconds=0, fail=True)["id"])
    wait_for(worker, db, ok)
    assert wait_for(worker, db, failed).status == "failed"

    items = user_client.get(NOTIFICATIONS).json()["items"]
    assert [(i["run_id"], i["params"]["status"]) for i in items] == [(failed, "failed")]
    assert items[0]["params"]["error_code"]


@pytest.mark.parametrize(
    ("preference", "status", "seconds", "expected"),
    [
        ("none", "failed", 600, False),
        ("all", "succeeded", 0, True),
        ("long", "succeeded", LONG_RUN.total_seconds() - 1, False),
        ("long", "succeeded", LONG_RUN.total_seconds(), True),
        ("long", "cancelled", 5, False),
        ("long", "failed", 0, True),
    ],
)
def test_wants(preference: str, status: str, seconds: float, expected: bool) -> None:
    started = utcnow()
    run = Run(status=status, started_at=started, finished_at=started + timedelta(seconds=seconds))
    assert wants(preference, run) is expected


def _notification(db: Session, user: User, *, days_ago: int = 0) -> Notification:
    item = Notification(user_id=user.id, kind="run_finished", params={}, created_at=utcnow() - timedelta(days=days_ago))
    db.add(item)
    db.commit()
    return item


def test_only_own_notifications_are_seen_and_marked(
    user_client: TestClient, user: User, make_user: Callable[..., User], db: Session
) -> None:
    mine = _notification(db, user)
    other_client = login_as(user_client, make_user, "luis")
    theirs = _notification(db, db.scalars(select(User).where(User.username == "luis")).one())

    assert [i["id"] for i in user_client.get(NOTIFICATIONS).json()["items"]] == [mine.id]
    assert user_client.post(f"{NOTIFICATIONS}/read", json={"ids": [theirs.id]}).json() == {"unread": 1}
    assert other_client.get(f"{NOTIFICATIONS}/count").json() == {"unread": 1}
    assert user_client.post(f"{NOTIFICATIONS}/read", json={"all": True}).json() == {"unread": 0}
    assert other_client.get(f"{NOTIFICATIONS}/count").json() == {"unread": 1}


def test_read_body_needs_ids_or_all(user_client: TestClient) -> None:
    for body in ({}, {"ids": [1], "all": True}, {"ids": []}, {"all": False}):
        assert user_client.post(f"{NOTIFICATIONS}/read", json=body).status_code == 422, body


def test_count_does_not_keep_the_session_alive(user_client: TestClient, user: User, db: Session) -> None:
    """El sondeo de la campana no cuenta como actividad (cierre por inactividad)."""
    old = utcnow() - timedelta(minutes=10)
    db.query(UserSession).filter(UserSession.user_id == user.id).update({"last_seen_at": old})
    db.commit()

    assert user_client.get(f"{NOTIFICATIONS}/count").status_code == 200
    db.expire_all()
    seen = db.scalars(select(UserSession.last_seen_at).where(UserSession.user_id == user.id)).one()
    assert abs((seen - old).total_seconds()) < 1

    assert user_client.get(NOTIFICATIONS).status_code == 200
    db.expire_all()
    assert db.scalars(select(UserSession.last_seen_at).where(UserSession.user_id == user.id)).one() > old


def test_old_notifications_are_purged(user: User, db: Session) -> None:
    _notification(db, user, days_ago=91)
    recent = _notification(db, user, days_ago=89)

    assert purge_old(db) == 1
    db.commit()
    assert [n.id for n in db.scalars(select(Notification)).all()] == [recent.id]


def test_anonymous_is_401(client: TestClient) -> None:
    assert client.get(f"{NOTIFICATIONS}/count").status_code == 401


# --- F-1 y F-2 de 2026-12-22-unificacion/AUDIT_CODE.md -----------------------------------------------------------


def _count(db: Session) -> int:
    db.expire_all()
    return len(db.scalars(select(Notification)).all())


def test_failed_notification_does_not_block_closing_the_run(
    user_client: TestClient,
    worker: Worker,  # noqa: F811
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """F-1: si el aviso falla (aquí, al insertarlo), la ejecución se cierra igual y el error solo se registra."""
    _set_preference(user_client, "all")
    project = new_project(user_client)
    run_id = str(launch(user_client, project["id"], steps=1, step_seconds=0)["id"])
    wait_for(worker, db, run_id)
    before = _count(db)

    def broken(session: Session, run: Run) -> Notification:  # user_id NULL: falla el INSERT en el SAVEPOINT
        return Notification(user_id=None, kind="run_finished", run_id=run.id, params={})

    monkeypatch.setattr(notifications, "_build", broken)
    with caplog.at_level("WARNING", logger="app.domain.notifications"):
        assert finalize_run(run_id, "failed", error_code="job_error", only_if_running=False)

    db.expire_all()
    run = db.get(Run, run_id)
    assert run is not None and run.status == "failed" and run.error_code == "job_error"
    assert _count(db) == before
    assert any(r.getMessage() == "Aviso de fin de ejecución no creado" for r in caplog.records)


def test_none_preference_never_notifies(
    user_client: TestClient,
    worker: Worker,  # noqa: F811
    db: Session,
) -> None:
    _set_preference(user_client, "none")
    project = new_project(user_client)
    failed = str(launch(user_client, project["id"], steps=1, step_seconds=0, fail=True)["id"])
    assert wait_for(worker, db, failed).status == "failed"

    assert user_client.get(f"{NOTIFICATIONS}/count").json() == {"unread": 0}


def test_inactive_launcher_is_not_notified(
    user_client: TestClient,
    worker: Worker,  # noqa: F811
    user: User,
    db: Session,
) -> None:
    _set_preference(user_client, "all")
    project = new_project(user_client)
    run_id = str(launch(user_client, project["id"], steps=1, step_seconds=0)["id"])
    wait_for(worker, db, run_id)
    before = _count(db)

    db.execute(update(User).where(User.id == user.id).values(is_active=False))
    db.commit()
    assert finalize_run(run_id, "succeeded", only_if_running=False)

    assert _count(db) == before


def test_cancelling_a_queued_run_does_not_notify(user_client: TestClient, db: Session) -> None:
    _set_preference(user_client, "all")
    project = new_project(user_client)
    run = launch(user_client, project["id"], steps=1)

    assert user_client.post(f"/api/v1/runs/{run['id']}/cancel").json()["status"] == "cancelled"
    assert user_client.get(f"{NOTIFICATIONS}/count").json() == {"unread": 0}


def test_deleting_the_run_keeps_the_notification_without_link(
    user_client: TestClient,
    worker: Worker,  # noqa: F811
    db: Session,
) -> None:
    _set_preference(user_client, "all")
    project = new_project(user_client)
    run_id = str(launch(user_client, project["id"], steps=1, step_seconds=0)["id"])
    wait_for(worker, db, run_id)

    db.execute(delete(Run).where(Run.id == run_id))
    db.commit()

    items = user_client.get(NOTIFICATIONS).json()["items"]
    assert len(items) == 1 and items[0]["run_id"] is None
    assert items[0]["params"]["project_id"] == project["id"]


@pytest.mark.parametrize("body", [{}, {"ids": [1], "all": True}])
def test_read_needs_ids_or_all_and_says_so(user_client: TestClient, body: dict[str, object]) -> None:
    response = user_client.post(f"{NOTIFICATIONS}/read", json=body, headers={"Accept-Language": "en"})
    assert response.status_code == 422
    assert "Specify which notifications or mark them all, not both" in response.text
