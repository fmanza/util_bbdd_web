"""Dos peticiones reales que pasan a la vez la comprobación previa y coinciden al guardar (``app/db/conflicts.py``)."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import ORMExecuteState, Session

from app.db import models as m
from app.db.conflicts import unique
from app.db.models import AppSetting, User
from app.domain.projects.errors import ProjectNameTakenError

V1 = "/api/v1"
PG = {
    "name": "Ventas",
    "db_type": "postgresql",
    "params": {"host": "db.corp.local", "user": "lector", "database": "ventas", "port": 5432},
    "password": "clave-de-ejemplo",
}
type Call = tuple[str, str, dict[str, Any] | None]


def _query(name: str) -> dict[str, str]:
    return {"db_type": "postgresql", "name": name, "sql_template": "SELECT 1"}


@contextmanager
def _meet_before_writing(model: type[Any]) -> Iterator[list[int]]:
    """Hace esperar a la primera sesión que va a escribir ``model`` hasta que llegue la segunda."""
    barrier, met = threading.Barrier(2, timeout=10), list[int]()

    def wait(session: Session) -> None:
        if not session.info.get("met"):
            session.info["met"] = True
            met.append(barrier.wait())

    def before_flush(session: Session, *_: object) -> None:
        if any(isinstance(row, model) for row in (*session.new, *session.dirty)):
            wait(session)

    def on_execute(state: ORMExecuteState) -> None:
        if state.is_insert and state.bind_mapper is not None and state.bind_mapper.class_ is model:
            wait(state.session)

    event.listen(Session, "before_flush", before_flush)
    event.listen(Session, "do_orm_execute", on_execute)
    try:
        yield met
    finally:
        event.remove(Session, "before_flush", before_flush)
        event.remove(Session, "do_orm_execute", on_execute)


def _together(client: TestClient, model: type[Any], calls: tuple[Call, Call]) -> list[Any]:
    with _meet_before_writing(model) as met, ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda call: client.request(call[0], V1 + call[1], json=call[2]), calls))
    assert sorted(met) == [0, 1], "las dos peticiones no han coincidido"
    return sorted(responses, key=lambda response: int(response.status_code))


def _new(client: TestClient, url: str, body: dict[str, Any]) -> int:
    response = client.post(V1 + url, json=body)
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


@pytest.mark.parametrize(
    ("model", "url", "body"),
    [
        (m.Project, "/projects", {"name": "Ventas"}),
        (m.Connection, "/connections", PG),
        (m.User, "/users", {"username": "nuevo", "display_name": "N", "password": "otra-frase-de-paso"}),
        (m.Role, "/roles", {"name": "Lectores", "permissions": []}),
        (m.AllowlistEntry, "/admin/allowlist", {"pattern": "10.0.0.0/8"}),
        (m.NamedQuery, "/admin/queries", _query("ventas")),
    ],
)
def test_same_name_created_twice(admin_client: TestClient, model: type[Any], url: str, body: dict[str, Any]) -> None:
    created, conflict = _together(admin_client, model, (("POST", url, body), ("POST", url, body)))

    again = admin_client.post(V1 + url, json=body)  # la respuesta de siempre, cuando la comprobación sí lo ve
    assert (created.status_code, conflict.status_code, again.status_code) == (201, 409, 409)
    assert conflict.json()["code"] == again.json()["code"]


@pytest.mark.parametrize(
    ("model", "url", "body"),
    [
        (m.Project, "/projects", {"name": "ventas"}),
        (m.Connection, "/connections", {**PG, "name": "ventas"}),
        (m.Role, "/roles", {"name": "ventas", "permissions": []}),
        (m.NamedQuery, "/admin/queries", _query("ventas")),
    ],
)
def test_names_that_only_differ_in_case(
    admin_client: TestClient, model: type[Any], url: str, body: dict[str, Any]
) -> None:
    """El índice único distingue mayúsculas; la comprobación, no: se repite tras guardar."""
    created, conflict = _together(admin_client, model, (("POST", url, body), ("POST", url, {**body, "name": "VENTAS"})))
    assert (created.status_code, conflict.status_code) == (201, 409)
    listed = admin_client.get(V1 + url).json()
    names = [row["name"].lower() for row in (listed["items"] if isinstance(listed, dict) else listed)]
    assert names.count("ventas") == 1


@pytest.mark.parametrize("other", ["C", "c"])
@pytest.mark.parametrize(
    ("model", "url", "bodies"),
    [
        (m.Project, "/projects", [{"name": "A"}, {"name": "B"}]),
        (m.Connection, "/connections", [{**PG, "name": "A"}, {**PG, "name": "B"}]),
        (m.Role, "/roles", [{"name": "A"}, {"name": "B"}]),
        (m.NamedQuery, "/admin/queries", [_query("a"), _query("b")]),
    ],
)
def test_two_rows_renamed_to_the_same_name(
    admin_client: TestClient, model: type[Any], url: str, bodies: list[dict[str, Any]], other: str
) -> None:
    first, second = (_new(admin_client, url, body) for body in bodies)
    renamed, conflict = _together(
        admin_client, model, (("PATCH", f"{url}/{first}", {"name": "C"}), ("PATCH", f"{url}/{second}", {"name": other}))
    )
    assert (renamed.status_code, conflict.status_code) == (200, 409)


def test_same_member_or_alias_added_twice(admin_client: TestClient, make_user: Callable[..., User]) -> None:
    make_user("vera")
    project = _new(admin_client, "/projects", {"name": "Ventas"})
    member: Call = ("POST", f"/projects/{project}/members", {"username": "vera", "role": "viewer"})
    link: Call = (
        "POST",
        f"/projects/{project}/connections",
        {"connection_id": _new(admin_client, "/connections", PG), "alias": "origen"},
    )
    for model, call in ((m.ProjectMember, member), (m.ProjectConnection, link)):
        assert [r.status_code for r in _together(admin_client, model, (call, call))] == [201, 409]


@pytest.mark.parametrize(
    ("method", "url", "bodies"),
    [
        ("PATCH", "/admin/session-policy", ({"session_idle_minutes": 30}, {"session_idle_minutes": 45})),
        ("PATCH", "/admin/rate-limits", ({"rate_limit_api_per_minute": 700}, {"rate_limit_api_per_minute": 800})),
        ("PATCH", "/admin/run-limits", ({"timeout": 3600}, {"timeout": 7200})),
        ("PATCH", "/admin/storage", ({"run_retention_days": 30}, {"run_retention_days": 60})),
        ("POST", "/admin/storage/maintenance", (None, None)),
    ],
)
def test_same_setting_saved_twice(
    admin_client: TestClient, db: Session, method: str, url: str, bodies: tuple[Any, Any]
) -> None:
    """No hay nada repetido que avisar: las dos se guardan y queda la última."""
    responses = _together(admin_client, AppSetting, ((method, url, bodies[0]), (method, url, bodies[1])))

    assert all(response.is_success for response in responses), [r.text for r in responses]
    (stored,) = db.scalars(select(AppSetting)).all()
    if bodies[0] is not None:
        assert stored.value in [next(iter(body.values())) for body in bodies]


def test_setting_removed_while_another_admin_changes_it(admin_client: TestClient) -> None:
    url = f"{V1}/admin/session-policy"
    assert admin_client.patch(url, json={"session_idle_minutes": 30}).status_code == 200
    with ThreadPoolExecutor(8) as pool:
        bodies = [{"session_idle_minutes": value} for value in (None, 45) * 8]
        assert {r.status_code for r in pool.map(lambda body: admin_client.patch(url, json=body), bodies)} == {200}


def test_other_constraints_are_not_reported_as_a_repeated_name(db: Session) -> None:
    with pytest.raises(IntegrityError, match="FOREIGN KEY"), unique(db, "projects.name", ProjectNameTakenError()):
        db.add(m.Project(owner_id=999, name="Sin dueño"))
