"""``/api/v1/admin/server-image``: solo administradores de ejecuciones, y sin rutas del servidor."""

from __future__ import annotations

from collections.abc import Callable

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.db.models import User
from tests.api.test_projects import login_as

URL = "/api/v1/admin/server-image"


def test_an_admin_sees_the_variants_without_paths(
    user_client: TestClient, make_user: Callable[..., User], settings: Settings
) -> None:
    response = login_as(user_client, make_user, "root", role="admin").get(URL)

    assert response.status_code == 200
    variants = {v["name"]: v for v in response.json()["variants"]}
    assert {name: v["build_arg"] for name, v in variants.items()} == {
        "oracle_thick": "WITH_ORACLE_THICK",
        "odbc": "WITH_ODBC",
        "hsqldb": "WITH_HSQLDB",
    }
    assert [c["name"] for c in variants["oracle_thick"]["checks"]] == ["libaio", "instant_client"]
    assert settings.files_dir.name not in response.text


def test_without_the_permission_it_is_forbidden(user_client: TestClient) -> None:
    assert user_client.get(URL).status_code == 403


def test_without_a_session_it_is_unauthorized(client: TestClient) -> None:
    assert client.get(URL).status_code == 401
