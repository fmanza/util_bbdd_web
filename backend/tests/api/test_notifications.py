"""Notificaciones al terminar una ejecución (M5): preferencia, aviso, lectura, aislamiento, sesión pasiva y purga."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Notification, Run, User, UserSession, utcnow
from app.domain.notifications import LONG_RUN, purge_old, wants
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
