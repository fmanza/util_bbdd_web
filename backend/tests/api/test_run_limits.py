"""Límites de tiempo administrables (ADR-017): ``/api/v1/admin/run-limits``, el catálogo y el worker."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AppSetting, AuditEntry, User
from app.domain.runs.limit_settings import effective_limits
from app.domain.runs.limits import idle_timeout, job_timeout
from tests.api.test_projects import login_as

URL = "/api/v1/admin/run-limits"


def _admin(client: TestClient, make_user: Callable[..., User]) -> TestClient:
    return login_as(client, make_user, "root", role="admin")


def _operation(state: dict[str, object], name: str) -> dict[str, object]:
    operations = state["operations"]
    assert isinstance(operations, list)
    return next(o for o in operations if o["name"] == name)


def test_limits_default_to_env_and_catalog_and_can_be_changed_and_reset(
    user_client: TestClient, make_user: Callable[..., User], db: Session, settings: Settings
) -> None:
    admin = _admin(user_client, make_user)
    state = admin.get(URL).json()
    assert state["timeout"] == {"value": 3600, "default": 3600, "overridden": False}
    assert state["idle_timeout"] == {"value": 1800, "default": 1800, "overridden": False}
    graph = _operation(state, "relationship_graph")
    assert (graph["value"], graph["default_source"], graph["idle_timeout"]) == (21600, "catalog", True)
    assert _operation(state, "noop")["default_source"] == "global"

    changed = admin.patch(URL, json={"timeout": 7200, "operations": {"relationship_graph": 43200}}).json()
    assert changed["timeout"] == {"value": 7200, "default": 3600, "overridden": True}
    assert _operation(changed, "relationship_graph")["value"] == 43200
    assert _operation(changed, "relationship_graph")["overridden"] is True
    # El límite general cambiado es el valor por defecto de las operaciones sin límite propio.
    assert (_operation(changed, "noop")["value"], _operation(changed, "noop")["default"]) == (7200, 7200)

    # El catálogo y el worker ven los cambios sin reiniciar.
    catalog = {o["name"]: o for o in admin.get("/api/v1/operations").json()}
    assert (catalog["relationship_graph"]["timeout_seconds"], catalog["noop"]["timeout_seconds"]) == (43200, 7200)
    limits = effective_limits(db, settings)
    assert (job_timeout("relationship_graph", limits), job_timeout("noop", limits)) == (43200, 7200)

    reset = admin.patch(URL, json={"operations": {"relationship_graph": None}, "idle_timeout": 0}).json()
    assert _operation(reset, "relationship_graph")["value"] == 21600
    assert reset["timeout"]["value"] == 7200  # lo que no se envía no cambia
    assert idle_timeout("relationship_graph", effective_limits(db, settings)) is None  # 0 = desactivada
    assert db.get(AppSetting, "job_timeout_overrides") is None  # sin operaciones cambiadas no queda la fila

    entries = db.scalars(select(AuditEntry).where(AuditEntry.action == "run.limits_update")).all()
    assert [e.details["changes"] for e in entries][:2] == [
        # Solo lo que fija el admin: las operaciones que heredan el límite general no se anotan.
        {"timeout": {"from": 3600, "to": 7200}, "operations.relationship_graph": {"from": 21600, "to": 43200}},
        {"idle_timeout": {"from": 1800, "to": 0}, "operations.relationship_graph": {"from": 43200, "to": 21600}},
    ]


def test_limits_validation_and_permission(user_client: TestClient, make_user: Callable[..., User], db: Session) -> None:
    admin = _admin(user_client, make_user)
    for wrong in (
        {"timeout": 59}, {"timeout": 7 * 24 * 3600 + 1}, {"idle_timeout": -1}, {"idle_timeout": 86401},
        {"operations": {"relationship_graph": 30}}, {"x": 1},
    ):  # fmt: skip
        assert admin.patch(URL, json=wrong).status_code == 422, wrong
    unknown = admin.patch(URL, json={"operations": {"no_existe": 600}}, headers={"Accept-Language": "es"})
    assert unknown.status_code == 422
    assert "Operaciones desconocidas: no_existe" in str(unknown.json())

    assert user_client.get(URL).status_code == 403
    assert user_client.patch(URL, json={"timeout": 600}).status_code == 403
    assert TestClient(user_client.app, base_url="https://testserver").get(URL).status_code == 401


def test_invalid_stored_limits_are_ignored(
    user_client: TestClient, make_user: Callable[..., User], db: Session
) -> None:
    db.add(AppSetting(key="job_timeout_seconds", value=5))
    db.add(AppSetting(key="job_timeout_overrides", value={"retirada": 600, "compare": 900}))
    db.commit()

    state = _admin(user_client, make_user).get(URL).json()

    assert state["timeout"] == {"value": 3600, "default": 3600, "overridden": False}
    assert _operation(state, "compare")["value"] == 900
    assert all(o["name"] != "retirada" for o in state["operations"])
