"""Ejecuciones guardadas por proyecto (M2): guardar, validar, lanzar y permisos."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AuditEntry, Run, User
from app.domain.runs.operations import OPERATIONS
from app.domain.runs.targets import WRITE_OPERATIONS
from tests.api.test_projects import login_as, new_project
from tests.api.test_runs import launch


@pytest.fixture
def project(user_client: TestClient) -> dict[str, object]:
    return new_project(user_client)


def _presets(project: dict[str, object]) -> str:
    return f"/api/v1/projects/{project['id']}/presets"


def _save(client: TestClient, project: dict[str, object], **body: object) -> dict[str, object]:
    response = client.post(_presets(project), json=body)
    assert response.status_code == 201, response.text
    saved: dict[str, object] = response.json()
    return saved


def _add_sqlite_connection(client: TestClient, project: dict[str, object], alias: str) -> None:
    connection_id = client.post(
        "/api/v1/connections", json={"name": f"Demo {alias}", "db_type": "sqlite", "params": {"database": "x.db"}}
    ).json()["id"]
    response = client.post(
        f"/api/v1/projects/{project['id']}/connections", json={"connection_id": connection_id, "alias": alias}
    )
    assert response.status_code in (200, 201), response.text


def test_save_list_launch_and_audit(user_client: TestClient, project: dict[str, object], db: Session) -> None:
    saved = _save(user_client, project, name="  Diaria  ", operation="noop", params={"steps": 2, "step_seconds": 0})

    assert saved["name"] == "Diaria"
    assert saved["valid"] is True and saved["invalid_reason"] is None
    assert saved["params"] == {"steps": 2, "step_seconds": 0.0, "fail": False, "connection": None}
    assert [p["name"] for p in user_client.get(_presets(project)).json()] == ["Diaria"]

    run = user_client.post(f"{_presets(project)}/{saved['id']}/runs")
    assert run.status_code == 202, run.text
    assert run.json()["operation"] == "noop" and run.json()["params"]["steps"] == 2

    created = db.scalars(select(AuditEntry).where(AuditEntry.action == "run.create")).one()
    assert created.details["preset_id"] == saved["id"]
    assert db.scalars(select(AuditEntry).where(AuditEntry.action == "project.preset_create")).one()


def test_save_from_a_run_of_the_project(user_client: TestClient, project: dict[str, object]) -> None:
    run = launch(user_client, project["id"], steps=4, step_seconds=0)

    saved = _save(user_client, project, name="Copia", from_run=run["id"])

    assert saved["operation"] == "noop" and saved["params"]["steps"] == 4
    other = new_project(user_client, "Otro")
    assert user_client.post(_presets(other), json={"name": "X", "from_run": run["id"]}).status_code == 404


def test_names_are_unique_per_project_and_bodies_are_exclusive(
    user_client: TestClient, project: dict[str, object]
) -> None:
    _save(user_client, project, name="Diaria", operation="noop", params={})

    assert user_client.post(_presets(project), json={"name": "Diaria", "operation": "noop"}).status_code == 409
    assert user_client.post(_presets(project), json={"name": "Sin origen"}).status_code == 422
    both = {"name": "Las dos", "operation": "noop", "from_run": "0" * 26}
    assert user_client.post(_presets(project), json=both).status_code == 422
    assert (
        user_client.post(
            _presets(project), json={"name": "Mal", "operation": "noop", "params": {"steps": 99}}
        ).status_code
        == 422
    )


@pytest.mark.parametrize("operation", sorted(name for name, spec in OPERATIONS.items() if not spec.form))
def test_operations_without_form_cannot_be_saved(
    user_client: TestClient, project: dict[str, object], operation: str
) -> None:
    """D-3 (regla 6): las escrituras en destino y la vista previa de la carga exigen confirmación cada vez."""
    response = user_client.post(_presets(project), json={"name": "X", "operation": operation, "params": {}})

    assert response.status_code == 422
    assert response.json()["code"] == "presets.operation_not_allowed"


def test_every_write_operation_is_excluded() -> None:
    assert all(not OPERATIONS[name].form for name in WRITE_OPERATIONS)


def test_removed_alias_marks_it_invalid_and_blocks_the_launch(
    user_client: TestClient, project: dict[str, object], db: Session
) -> None:
    _add_sqlite_connection(user_client, project, "origen")
    saved = _save(user_client, project, name="Con alias", operation="noop", params={"connection": "origen"})
    assert user_client.delete(f"/api/v1/projects/{project['id']}/connections/origen").status_code == 204

    listed = user_client.get(_presets(project)).json()[0]
    assert listed["valid"] is False
    assert "origen" in listed["invalid_reason"]
    assert user_client.post(f"{_presets(project)}/{saved['id']}/runs").status_code == 422
    assert db.scalars(select(Run)).all() == []
    # Los parámetros guardados no se tocan: se puede corregir con PATCH.
    fixed = user_client.patch(f"{_presets(project)}/{saved['id']}", json={"params": {"connection": None}})
    assert fixed.status_code == 200 and fixed.json()["valid"] is True


def test_rename_and_delete(user_client: TestClient, project: dict[str, object], db: Session) -> None:
    saved = _save(user_client, project, name="A", operation="noop", params={})
    _save(user_client, project, name="B", operation="noop", params={})
    url = f"{_presets(project)}/{saved['id']}"

    assert user_client.patch(url, json={"name": "B"}).status_code == 409
    assert user_client.patch(url, json={"name": "C"}).json()["name"] == "C"
    assert user_client.delete(url).status_code == 204
    assert user_client.delete(url).status_code == 404
    actions = {e.action for e in db.scalars(select(AuditEntry)).all()}
    assert {"project.preset_update", "project.preset_delete"} <= actions


def test_viewers_see_but_cannot_change_or_launch(
    user_client: TestClient, project: dict[str, object], make_user: Callable[..., User]
) -> None:
    saved = _save(user_client, project, name="Diaria", operation="noop", params={})
    viewer = login_as(user_client, make_user, "vera")
    user_client.post(f"/api/v1/projects/{project['id']}/members", json={"username": "vera"})
    url = f"{_presets(project)}/{saved['id']}"

    assert [p["name"] for p in viewer.get(_presets(project)).json()] == ["Diaria"]
    assert viewer.post(_presets(project), json={"name": "X", "operation": "noop"}).status_code == 403
    assert viewer.patch(url, json={"name": "Y"}).status_code == 403
    assert viewer.delete(url).status_code == 403
    assert viewer.post(f"{url}/runs").status_code == 403


def test_outsiders_get_404(user_client: TestClient, project: dict[str, object], make_user: Callable[..., User]) -> None:
    saved = _save(user_client, project, name="Diaria", operation="noop", params={})
    outsider = login_as(user_client, make_user, "luis")
    url = f"{_presets(project)}/{saved['id']}"

    assert outsider.get(_presets(project)).status_code == 404
    assert outsider.post(f"{url}/runs").status_code == 404
    other = new_project(outsider, "De Luis")
    assert outsider.post(f"/api/v1/projects/{other['id']}/presets/{saved['id']}/runs").status_code == 404


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ({"name": "x"}, "Indica la operación con sus parámetros"),
        ({"name": "x", "from_run": "0" * 26, "params": {}}, "Al copiar una ejecución no se envían parámetros"),
    ],
)
def test_incoherent_source_says_why(
    user_client: TestClient, project: dict[str, object], body: dict[str, object], reason: str
) -> None:
    response = user_client.post(_presets(project), json=body)
    assert response.status_code == 422
    assert reason in response.text
