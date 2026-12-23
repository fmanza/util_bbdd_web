"""Tokens de API personales (M4): alcance, ciclo de vida, secreto y abuso."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from datetime import timedelta

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1 import router as v1_router
from app.core.config import Settings
from app.core.security import hash_token
from app.db.models import ApiToken, AuditEntry, Run, User, UserSession, utcnow
from app.domain.identity.audit import CLI_CONTEXT
from app.domain.identity.roles import builtin_role
from app.domain.identity.tokens import SCOPES, TokenScope, create_token
from app.domain.runs.operations import OPERATIONS
from app.main import create_app
from tests.conftest import ADMIN_PASSWORD, USER_PASSWORD, do_login, grant

MINE = "/api/v1/auth/me/tokens"
ALL = "/api/v1/admin/tokens"
Issue = Callable[..., str]

#: Únicos endpoints que admiten un token. Añadir uno es una decisión de seguridad: amplía lo que alcanza un token filtrado.
ALLOWED = {
    "list_operations": "runs:read",
    "list_projects": "runs:read",
    "get_project": "runs:read",
    "list_presets": "runs:read",
    "list_project_runs": "runs:read",
    "list_my_runs": "runs:read",
    "get_run": "runs:read",
    "run_events": "runs:read",
    "download_artifact": "runs:read",
    "preview_artifact": "runs:read",
    "get_markdown_pages": "runs:read",
    "get_diff": "runs:read",
    "get_diff_evolution": "runs:read",
    "get_plan": "runs:read",
    "get_migration_report": "runs:read",
    "get_undo_report": "runs:read",
    "get_dump_preview": "runs:read",
    "get_dump_result": "runs:read",
    "get_dump_constraints": "runs:read",
    "get_bulk_preview": "runs:read",
    "get_bulk_result": "runs:read",
    "download_archive": "runs:read",
    "create_run": "runs:launch",
    "launch_preset": "runs:launch",
}


@pytest.fixture
def ci(migrated: Settings) -> Iterator[TestClient]:
    """Cliente sin cookies, como un job de CI."""
    with TestClient(create_app(migrated), base_url="https://testserver") as test_client:
        yield test_client


@pytest.fixture
def issue(db: Session, user: User) -> Issue:
    """Emite un token de ``ana`` (a la que da ``tokens.use``) y devuelve el secreto."""
    grant(db, user, "tokens.use")

    def _issue(*scopes: TokenScope, days: int = 30, name: str = "ci") -> str:
        return create_token(db, user, name=name, scopes=list(scopes or SCOPES), days=days, ctx=CLI_CONTEXT).secret

    return _issue


def _auth(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}"}


def _project(client: TestClient) -> int:
    response = client.post("/api/v1/projects", json={"name": "Migración"})
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


# --- alcance -----------------------------------------------------------------------------------------------------


def _routes() -> list[APIRoute]:
    found: list[APIRoute] = []

    def walk(router: object) -> None:
        for route in getattr(router, "routes", []):
            if isinstance(route, APIRoute):
                found.append(route)
            else:
                walk(getattr(route, "original_router", None) or getattr(route, "router", route))

    walk(v1_router)
    return found


def test_only_the_listed_endpoints_accept_tokens() -> None:
    routes = _routes()
    assert len(routes) > 100  # recorre la API entera
    marked = {
        route.endpoint.__name__: scope
        for route in routes
        if (scope := getattr(route.endpoint, deps._TOKEN_SCOPE, None)) is not None
    }
    assert marked == ALLOWED


def test_every_other_route_rejects_a_token_of_an_admin(ci: TestClient, db: Session, admin: User) -> None:
    """Petición real a cada ruta de OpenAPI con el token de un administrador, que tiene todos los permisos."""
    secret = create_token(db, admin, name="root", scopes=list(SCOPES), days=1, ctx=CLI_CONTEXT).secret
    allowed_ids = {
        (method, path)
        for path, item in ci.get("/api/openapi.json").json()["paths"].items() if path.startswith("/api/v1/")
        for method, operation in item.items() if operation["operationId"].split("_api_v1_")[0] in ALLOWED
    }  # fmt: skip
    assert len(allowed_ids) == len(ALLOWED)
    checked = 0
    for path, item in ci.get("/api/openapi.json").json()["paths"].items():
        if not path.startswith("/api/v1/"):
            continue
        for method in item:
            if (method, path) in allowed_ids:
                continue
            url = path
            while "{" in url:
                url = url[: url.index("{")] + "1" + url[url.index("}") + 1 :]
            response = ci.request(method.upper(), url, headers=_auth(secret))
            assert response.status_code == 403, (method, path, response.status_code)
            assert response.json()["code"] == "api.token_not_allowed", (method, path)
            checked += 1
    assert checked > 80


def test_a_token_reads_and_launches_without_csrf(
    user_client: TestClient, ci: TestClient, issue: Issue, db: Session
) -> None:
    project = _project(user_client)
    secret = issue()
    assert ci.get("/api/v1/projects", headers=_auth(secret)).json()["total"] == 1
    launched = ci.post(
        f"/api/v1/projects/{project}/runs",
        json={"operation": "noop", "params": {"steps": 1, "step_seconds": 0}}, headers=_auth(secret),
    )  # fmt: skip
    assert launched.status_code == 202, launched.text
    run_id = launched.json()["id"]
    detail = ci.get(f"/api/v1/runs/{run_id}", headers=_auth(secret))
    assert detail.status_code == 200 and detail.json()["site_url"] is None
    entry = db.scalar(select(AuditEntry).where(AuditEntry.action == "run.create"))
    token = db.scalar(select(ApiToken))
    assert entry is not None and entry.details is not None and token is not None
    assert entry.details["api_token"] == token.prefix and entry.actor_username == "ana"
    # Ni cancelar, ni relanzar, ni purgar: no están en los ámbitos aprobados (D-7).
    for method, suffix in (("POST", "/cancel"), ("POST", "/relaunch"), ("DELETE", "")):
        assert ci.request(method, f"/api/v1/runs/{run_id}{suffix}", headers=_auth(secret)).status_code == 403


@pytest.mark.parametrize("operation", [name for name, spec in OPERATIONS.items() if not spec.form])
def test_a_token_never_launches_a_write(
    ci: TestClient, db: Session, admin: User, client: TestClient, operation: str
) -> None:
    do_login(client, "admin", ADMIN_PASSWORD)
    project = _project(client)
    secret = create_token(db, admin, name="root", scopes=["runs:launch"], days=1, ctx=CLI_CONTEXT).secret
    response = ci.post(
        f"/api/v1/projects/{project}/runs", json={"operation": operation, "params": {}}, headers=_auth(secret)
    )
    assert response.status_code == 403 and response.json()["code"] == "runs.token_operation"
    assert db.scalar(select(Run)) is None


def test_scopes_are_independent(user_client: TestClient, ci: TestClient, issue: Issue) -> None:
    project = _project(user_client)
    body = {"operation": "noop", "params": {}}
    read, launch = _auth(issue("runs:read")), _auth(issue("runs:launch"))
    assert ci.post(f"/api/v1/projects/{project}/runs", json=body, headers=read).json()["code"] == "api.token_scope"
    assert ci.get("/api/v1/runs", headers=launch).status_code == 403
    assert ci.get("/api/v1/runs", headers=read).status_code == 200


def test_a_token_sees_only_the_projects_of_its_user(
    client: TestClient, admin: User, ci: TestClient, issue: Issue
) -> None:
    do_login(client, "admin", ADMIN_PASSWORD)
    project = _project(client)
    secret = issue()
    assert ci.get(f"/api/v1/projects/{project}", headers=_auth(secret)).status_code == 404
    body = {"operation": "noop", "params": {}}
    assert ci.post(f"/api/v1/projects/{project}/runs", json=body, headers=_auth(secret)).status_code == 404


# --- ciclo de vida -----------------------------------------------------------------------------------------------


def test_create_list_and_revoke(user_client: TestClient, ci: TestClient, db: Session, user: User) -> None:
    body = {
        "name": " CI nocturno ",
        "scopes": ["runs:launch", "runs:read"],
        "expires_in_days": 90,
        "current_password": USER_PASSWORD,
    }
    assert user_client.post(MINE, json=body).status_code == 403  # sin tokens.use
    grant(db, user, "tokens.use")
    created = user_client.post(MINE, json=body)
    assert created.status_code == 201, created.text
    token = created.json()
    secret = token["token"]
    assert secret.startswith("ubw_pat_" + token["prefix"]) and len(secret) > 48
    assert token["name"] == "CI nocturno" and token["scopes"] == ["runs:read", "runs:launch"]
    assert created.headers["cache-control"] == "no-store"
    listed = user_client.get(MINE)
    assert listed.json()["max_tokens"] == 10 and "token" not in listed.json()["items"][0]
    assert secret not in listed.text

    assert ci.get("/api/v1/runs", headers=_auth(secret)).status_code == 200
    assert user_client.get(MINE).json()["items"][0]["last_used_at"] is not None
    assert user_client.delete(f"{MINE}/{token['id']}").status_code == 204
    assert ci.get("/api/v1/runs", headers=_auth(secret)).status_code == 401
    assert user_client.delete(f"{MINE}/{token['id']}").status_code == 404
    actions = [a for a in db.scalars(select(AuditEntry.action)) if a.startswith("token.")]
    assert actions == ["token.create", "token.revoke"]


@pytest.mark.parametrize(
    "change",
    [{"expires_in_days": 366}, {"expires_in_days": 0}, {"expires_in_days": None}, {"scopes": []},
     {"scopes": ["admin"]}, {"name": "  "}, {"user_id": 1}],
)  # fmt: skip
def test_invalid_tokens_are_rejected(
    user_client: TestClient, db: Session, user: User, change: dict[str, object]
) -> None:
    grant(db, user, "tokens.use")
    body = {"name": "x", "scopes": ["runs:read"], "expires_in_days": 30, "current_password": USER_PASSWORD, **change}
    assert user_client.post(MINE, json=body).status_code == 422


def test_at_most_ten_active_tokens(user_client: TestClient, db: Session, issue: Issue) -> None:
    for _ in range(10):
        issue()
    body = {"name": "x", "scopes": ["runs:read"], "expires_in_days": 30, "current_password": USER_PASSWORD}
    response = user_client.post(MINE, json=body)
    assert response.status_code == 409 and "10 tokens" in response.json()["detail"]
    assert len(user_client.get(MINE).json()["items"]) == 10
    db.execute(update(ApiToken).where(ApiToken.id == 1).values(expires_at=utcnow() - timedelta(days=1)))
    db.commit()
    assert user_client.post(MINE, json=body).status_code == 201  # los caducados no cuentan


def test_an_expired_token_stops_working(ci: TestClient, db: Session, issue: Issue) -> None:
    secret = issue()
    db.execute(update(ApiToken).values(expires_at=utcnow()))
    db.commit()
    response = ci.get("/api/v1/runs", headers={**_auth(secret), "Accept-Language": "en"})
    assert response.status_code == 401 and "has expired" in response.json()["detail"]


@pytest.mark.parametrize("change", ["deactivate", "role", "permission"])
def test_losing_access_revokes_the_tokens_for_good(
    client: TestClient, admin: User, ci: TestClient, db: Session, user: User, issue: Issue, change: str
) -> None:
    secret = issue()
    do_login(client, "admin", ADMIN_PASSWORD)
    role_id = user.role_id
    if change == "permission":
        url, off, on = f"/api/v1/roles/{role_id}", {"permissions": []}, {"permissions": ["tokens.use"]}
    elif change == "role":
        url = f"/api/v1/users/{user.id}"
        off, on = {"role_id": builtin_role(db, "user").id}, {"role_id": role_id}
    else:
        url, off, on = f"/api/v1/users/{user.id}", {"is_active": False}, {"is_active": True}
    assert client.patch(url, json=off).status_code == 200
    assert ci.get("/api/v1/runs", headers=_auth(secret)).status_code == 401
    assert client.patch(url, json=on).status_code == 200
    assert ci.get("/api/v1/runs", headers=_auth(secret)).status_code == 401  # devolver el acceso no lo recupera
    assert "token.revoke_all" in set(db.scalars(select(AuditEntry.action)))


def test_changing_the_password_keeps_the_tokens(user_client: TestClient, ci: TestClient, issue: Issue) -> None:
    secret = issue()
    changed = user_client.post(
        "/api/v1/auth/password", json={"current_password": USER_PASSWORD, "new_password": "otra-frase-de-paso-1234"}
    )
    assert changed.status_code in (200, 204), changed.text
    assert ci.get("/api/v1/runs", headers=_auth(secret)).status_code == 200  # D-8


def test_a_user_only_manages_their_own_and_an_admin_manages_all(
    client: TestClient, db: Session, admin: User, user: User, issue: Issue, ci: TestClient
) -> None:
    secret = issue(name="nocturno")
    foreign = create_token(db, admin, name="otro", scopes=["runs:read"], days=1, ctx=CLI_CONTEXT).token.id
    do_login(client, "ana", USER_PASSWORD)
    assert client.delete(f"{MINE}/{foreign}").status_code == 404
    assert client.get(ALL).status_code == 403 and client.delete(f"{ALL}/{foreign}").status_code == 403
    do_login(client, "admin", ADMIN_PASSWORD)
    page = client.get(ALL, params={"q": "NOCT"})
    assert page.json()["total"] == 1 and page.json()["items"][0]["username"] == "ana"
    assert secret not in page.text and hash_token(secret) not in page.text
    assert client.delete(f"{ALL}/{page.json()['items'][0]['id']}").status_code == 204
    assert ci.get("/api/v1/runs", headers=_auth(secret)).status_code == 401


# --- secreto y abuso ---------------------------------------------------------------------------------------------


def test_the_secret_is_never_stored_nor_logged(
    user_client: TestClient, ci: TestClient, db: Session, user: User, caplog: pytest.LogCaptureFixture,
    migrated: Settings,
) -> None:  # fmt: skip
    grant(db, user, "tokens.use")
    with caplog.at_level(logging.DEBUG):
        body = {"name": "x", "scopes": ["runs:read"], "expires_in_days": 1, "current_password": USER_PASSWORD}
        secret = user_client.post(MINE, json=body).json()["token"]
        ci.get("/api/v1/runs", headers=_auth(secret))
        ci.get("/api/v1/users", headers=_auth(secret))
        ci.get("/api/v1/runs", headers=_auth(secret + "x"))
    assert secret not in caplog.text and all(secret not in str(vars(r)) for r in caplog.records)
    stored = b"".join(p.read_bytes() for p in migrated.data_dir.glob("config.db*"))
    assert hash_token(secret).encode() in stored and secret.encode() not in stored


def test_session_and_token_together_are_rejected(user_client: TestClient, issue: Issue) -> None:
    response = user_client.get("/api/v1/runs", headers=_auth(issue()))
    assert response.status_code == 400 and response.json()["code"] == "api.ambiguous_auth"


def test_other_authorization_headers_are_ignored(user_client: TestClient, ci: TestClient) -> None:
    for value in ("Basic dXNlcjpwYXNz", "Bearer eyJhbGciOi", "ubw_pat_suelto", ""):
        assert user_client.get("/api/v1/runs", headers={"Authorization": value}).status_code == 200
        assert ci.get("/api/v1/runs", headers={"Authorization": value}).status_code == 401


def test_a_bad_token_does_not_skip_csrf_nor_log_in(ci: TestClient, user: User) -> None:
    login = {"username": "ana", "password": USER_PASSWORD}
    assert ci.post("/api/v1/auth/login", json=login, headers=_auth("ubw_pat_falso")).status_code == 401
    assert not ci.cookies


def test_invented_tokens_share_the_limit_of_their_ip(
    migrated: Settings, db: Session, issue: Issue, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = issue()
    limited = migrated.model_copy(update={"rate_limit_enabled": True, "rate_limit_anonymous_per_minute": 5})
    with TestClient(create_app(limited), base_url="https://testserver") as client:
        codes = [client.get("/api/v1/runs", headers=_auth(f"ubw_pat_{n}")).status_code for n in range(7)]
        assert codes == [401] * 5 + [429] * 2
        assert client.get("/api/v1/runs", headers=_auth(secret)).status_code == 429


def test_using_a_token_opens_no_session(ci: TestClient, db: Session, issue: Issue) -> None:
    response = ci.get("/api/v1/runs", headers=_auth(issue()))
    assert "set-cookie" not in response.headers and db.scalar(select(UserSession)) is None


def test_an_open_session_is_not_enough_to_create_a_token(
    client: TestClient, db: Session, user: User, migrated: Settings
) -> None:
    grant(db, user, "tokens.use")
    limited = migrated.model_copy(update={"rate_limit_enabled": True, "rate_limit_login_failures": 3})
    body = {"name": "x", "scopes": ["runs:read"], "expires_in_days": 365}
    with TestClient(create_app(limited), base_url="https://testserver") as thief:
        thief.app.dependency_overrides[deps.effective_settings_dep] = lambda: limited  # type: ignore[attr-defined]
        do_login(thief, "ana", USER_PASSWORD)
        assert thief.post(MINE, json=body).status_code == 422
        codes = [thief.post(MINE, json={**body, "current_password": "adivina"}).status_code for _ in range(4)]
        assert codes == [400, 400, 400, 429]
    assert db.scalar(select(ApiToken)) is None
    failures = db.scalars(select(AuditEntry.outcome).where(AuditEntry.action == "token.create")).all()
    assert failures == ["failure"] * 3


def test_a_token_never_uploads(ci: TestClient, issue: Issue) -> None:
    """El rechazo temprano de subidas decide antes que las dependencias del endpoint."""
    for secret, status in ((issue(), 403), ("ubw_pat_falso", 401)):
        response = ci.post("/api/v1/projects/1/uploads", files={"file": ("a.csv", b"a")}, headers=_auth(secret))
        assert response.status_code == status
