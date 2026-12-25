"""Ajustes administrables ampliados (ADR-018): capacidad y memoria por job, explorador, plantillas, política de sesión
y límites de peticiones.

Cada ajuste parte de su variable ``UBW_*``, se cambia desde la web, se aplica sin reiniciar a quien lo usa y vuelve a la
variable con ``null``.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AppSetting, AuditEntry, User
from app.domain.admin_settings import effective
from app.domain.runs.limit_settings import effective_limits
from tests.api.test_projects import login_as, new_project
from tests.api.test_upload_guard import _TEMPLATES, _auth, _post
from tests.conftest import USER_PASSWORD

LIMITS = "/api/v1/admin/run-limits"
POLICY = "/api/v1/admin/session-policy"
RATE_LIMITS = "/api/v1/admin/rate-limits"
STORAGE = "/api/v1/admin/storage"


def _admin(client: TestClient, make_user: Callable[..., User]) -> TestClient:
    return login_as(client, make_user, "root", role="admin")


def test_capacity_and_explorer_limits_default_to_env_change_and_reset(
    user_client: TestClient, make_user: Callable[..., User], db: Session, settings: Settings
) -> None:
    admin = _admin(user_client, make_user)
    state = admin.get(LIMITS).json()
    assert state["capacity"]["worker_concurrency"] == {"value": 2, "default": 2, "overridden": False}
    assert state["capacity"]["job_memory_limit_mb"] == {"value": 0, "default": 0, "overridden": False}
    assert state["explorer"]["query_max_rows"] == {"value": 1000, "default": 1000, "overridden": False}
    assert state["explorer"]["query_timeout_seconds"]["value"] == 30.0
    assert isinstance(state["memory_supported"], bool)

    changed = admin.patch(
        LIMITS,
        json={
            "capacity": {"worker_concurrency": 4, "job_memory_limit_mb": 2048},
            "explorer": {"query_max_rows": 50, "connection_test_timeout": 5},
        },
    ).json()
    assert changed["capacity"]["worker_concurrency"] == {"value": 4, "default": 2, "overridden": True}
    assert changed["capacity"]["job_memory_limit_mb"]["value"] == 2048
    assert changed["capacity"]["graph_workers"]["overridden"] is False  # lo que no se envía no cambia
    assert changed["explorer"]["query_max_rows"]["value"] == 50
    # El worker (límites efectivos) y los demás consumidores (ajustes efectivos) los ven sin reiniciar.
    limits = effective_limits(db, settings)
    assert (limits.worker_concurrency, limits.job_memory_limit_mb) == (4, 2048)
    full = effective(db, settings)
    assert (full.query_max_rows, full.connection_test_timeout, full.worker_concurrency) == (50, 5.0, 4)

    reset = admin.patch(LIMITS, json={"capacity": {"worker_concurrency": None}, "explorer": {"query_max_rows": None}})
    assert reset.json()["capacity"]["worker_concurrency"] == {"value": 2, "default": 2, "overridden": False}
    assert db.get(AppSetting, "query_max_rows") is None
    assert effective(db, settings).query_max_rows == 1000

    entries = db.scalars(select(AuditEntry).where(AuditEntry.action == "run.limits_update")).all()
    assert entries[0].details["changes"]["capacity.worker_concurrency"] == {"from": 2, "to": 4}
    assert entries[0].details["changes"]["explorer.query_max_rows"] == {"from": 1000, "to": 50}


def test_capacity_ranges_of_the_web(user_client: TestClient, make_user: Callable[..., User]) -> None:
    admin = _admin(user_client, make_user)

    too_low = admin.patch(LIMITS, json={"capacity": {"job_memory_limit_mb": 100}})
    assert too_low.status_code == 422
    assert "256 MB" in too_low.text
    assert admin.patch(LIMITS, json={"capacity": {"job_memory_limit_mb": 0}}).status_code == 200  # 0 = sin tope
    assert (
        admin.patch(LIMITS, json={"capacity": {"worker_concurrency": 17}}).status_code == 422
    )  # la variable admite 32
    assert admin.patch(LIMITS, json={"explorer": {"query_max_rows": 0}}).status_code == 422
    assert admin.patch(LIMITS, json={"capacity": {"otro": 1}}).status_code == 422


def test_an_out_of_range_row_is_ignored(db: Session, settings: Settings) -> None:
    db.add(AppSetting(key="worker_concurrency", value=99))
    db.add(AppSetting(key="password_min_length", value=8))
    db.commit()

    full = effective(db, settings)

    assert (full.worker_concurrency, full.password_min_length) == (2, 12)


def test_the_queue_limit_from_the_web_applies_to_new_runs(
    user_client: TestClient, make_user: Callable[..., User]
) -> None:
    admin = _admin(user_client, make_user)
    assert admin.patch(LIMITS, json={"capacity": {"max_queued_per_user": 1}}).status_code == 200
    project = new_project(user_client)
    url = f"/api/v1/projects/{project['id']}/runs"

    assert user_client.post(url, json={"operation": "noop"}).status_code == 202
    assert user_client.post(url, json={"operation": "noop"}).status_code == 429


def test_template_limits_are_storage_settings(user_client: TestClient, make_user: Callable[..., User]) -> None:
    admin = _admin(user_client, make_user)
    state = admin.get(STORAGE).json()
    assert state["template_max_mb"] == {"value": 10, "default": 10, "overridden": False}
    assert state["templates_per_scope"]["value"] == 20

    assert admin.patch(STORAGE, json={"template_max_mb": 201}).status_code == 422
    changed = admin.patch(STORAGE, json={"template_max_mb": 1, "templates_per_scope": 3}).json()
    assert changed["template_max_mb"] == {"value": 1, "default": 10, "overridden": True}

    # La guarda de subidas aplica el límite de la web antes de leer el cuerpo.
    status, body = _post(user_client, _TEMPLATES, {**_auth(user_client), "content-length": str(2 * 1024 * 1024)})
    assert status == 413 and "1 MB" in body["detail"]


def test_session_policy_defaults_change_reset_and_audit(
    user_client: TestClient, make_user: Callable[..., User], db: Session
) -> None:
    admin = _admin(user_client, make_user)
    state = admin.get(POLICY).json()
    assert state["password_min_length"] == {"value": 12, "default": 12, "overridden": False}
    assert state["session_idle_minutes"]["value"] == 60

    changed = admin.patch(POLICY, json={"password_min_length": 20, "login_max_attempts": 3}).json()
    assert changed["password_min_length"] == {"value": 20, "default": 12, "overridden": True}
    assert changed["login_max_attempts"]["value"] == 3

    # La política nueva se aplica al cambiar la contraseña, sin reiniciar.
    weak = user_client.post(
        "/api/v1/auth/password", json={"current_password": USER_PASSWORD, "new_password": "frase-de-19-letras!"}
    )
    assert weak.status_code == 400
    assert "20" in weak.json()["detail"]

    assert admin.patch(POLICY, json={"password_min_length": None}).json()["password_min_length"]["overridden"] is False
    entries = db.scalars(select(AuditEntry).where(AuditEntry.action == "session.policy_update")).all()
    assert [e.details["changes"] for e in entries][0] == {
        "password_min_length": {"from": 12, "to": 20},
        "login_max_attempts": {"from": 5, "to": 3},
    }


def test_session_policy_ranges_keep_the_asvs_minimums(user_client: TestClient, make_user: Callable[..., User]) -> None:
    admin = _admin(user_client, make_user)

    assert admin.patch(POLICY, json={"password_min_length": 8}).status_code == 422  # la variable admite 8
    assert admin.patch(POLICY, json={"login_max_attempts": 50}).status_code == 422
    assert admin.patch(POLICY, json={"session_idle_minutes": 1}).status_code == 422
    assert admin.patch(POLICY, json={"otro": 1}).status_code == 422


def test_idle_timeout_from_the_web_closes_open_sessions(
    user_client: TestClient, make_user: Callable[..., User], db: Session, settings: Settings
) -> None:
    admin = _admin(user_client, make_user)
    assert admin.patch(POLICY, json={"session_idle_minutes": 5}).status_code == 200
    assert effective(db, settings).session_idle_minutes == 5
    assert user_client.get("/api/v1/auth/me").status_code == 200  # sigue dentro del plazo nuevo


def test_settings_permissions(user_client: TestClient) -> None:
    assert user_client.get(POLICY).status_code == 403
    assert user_client.patch(LIMITS, json={"capacity": {"worker_concurrency": 4}}).status_code == 403


def test_rate_limits_default_change_reset_and_audit(
    user_client: TestClient, make_user: Callable[..., User], db: Session, settings: Settings
) -> None:
    admin = _admin(user_client, make_user)
    state = admin.get(RATE_LIMITS).json()
    assert state["enabled"] is settings.rate_limit_enabled
    default = settings.rate_limit_login_per_minute
    assert state["rate_limit_login_per_minute"] == {"value": default, "default": default, "overridden": False}

    changed = admin.patch(RATE_LIMITS, json={"rate_limit_login_per_minute": 10, "rate_limit_uploads_per_hour": 20})
    assert changed.status_code == 200
    assert changed.json()["rate_limit_login_per_minute"] == {"value": 10, "default": default, "overridden": True}
    full = effective(db, settings)
    assert (full.rate_limit_login_per_minute, full.rate_limit_uploads_per_hour) == (10, 20)

    reset = admin.patch(RATE_LIMITS, json={"rate_limit_login_per_minute": None}).json()
    assert reset["rate_limit_login_per_minute"]["overridden"] is False
    entries = db.scalars(select(AuditEntry).where(AuditEntry.action == "session.rate_limits_update")).all()
    assert entries[0].details["changes"] == {
        "rate_limit_login_per_minute": {"from": default, "to": 10},
        "rate_limit_uploads_per_hour": {"from": settings.rate_limit_uploads_per_hour, "to": 20},
    }
    assert entries[0].target_type == "rate_limits"


def test_rate_limit_ranges_of_the_web(user_client: TestClient, make_user: Callable[..., User]) -> None:
    admin = _admin(user_client, make_user)

    # Por abajo, para no dejar la SPA en 429; por arriba, para que el login siga frenando la fuerza bruta.
    assert admin.patch(RATE_LIMITS, json={"rate_limit_api_per_minute": 60}).status_code == 422
    assert admin.patch(RATE_LIMITS, json={"rate_limit_anonymous_per_minute": 10}).status_code == 422
    assert admin.patch(RATE_LIMITS, json={"rate_limit_login_per_minute": 61}).status_code == 422
    assert admin.patch(RATE_LIMITS, json={"rate_limit_login_failures": 51}).status_code == 422
    assert admin.patch(RATE_LIMITS, json={"rate_limit_uploads_per_hour": 5}).status_code == 422
    # Desactivar el rate limiting no se hace desde la web.
    assert admin.patch(RATE_LIMITS, json={"rate_limit_enabled": False}).status_code == 422


def test_an_out_of_range_rate_limit_row_is_ignored(db: Session, settings: Settings) -> None:
    db.add(AppSetting(key="rate_limit_api_per_minute", value=1))
    db.commit()

    assert effective(db, settings).rate_limit_api_per_minute == settings.rate_limit_api_per_minute


def test_rate_limits_need_sessions_manage(user_client: TestClient) -> None:
    assert user_client.get(RATE_LIMITS).status_code == 403
    assert user_client.patch(RATE_LIMITS, json={"rate_limit_login_per_minute": 10}).status_code == 403


def test_me_reports_the_current_minimum_password_length(admin_client: TestClient) -> None:
    """La interfaz lo tenía fijo en 12: con otra política, pedía menos de lo que admite la API."""
    before = admin_client.get("/api/v1/auth/me").json()["password_min_length"]
    assert admin_client.patch(POLICY, json={"password_min_length": 20}).status_code == 200

    assert (before, admin_client.get("/api/v1/auth/me").json()["password_min_length"]) == (12, 20)
