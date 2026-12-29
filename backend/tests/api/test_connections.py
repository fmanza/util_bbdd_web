"""Motores, conexiones y allowlist por HTTP: permisos (401/403/404), secretos, prueba real con SQLite y errores."""

from __future__ import annotations

import io
import logging
import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cli import main as cli_main
from app.core.config import Settings
from app.db.models import AllowlistEntry, AuditEntry, Connection, User
from app.domain.connections import service
from app.integrations.util_bbdd import probe
from tests.conftest import USER_PASSWORD, do_login, grant

SECRET = "pg-secreta-123"
PG = {
    "name": "Ventas",
    "db_type": "postgresql",
    "params": {"host": "db.corp.local", "user": "lector", "database": "ventas", "port": 5432},
    "password": SECRET,
}


@pytest.fixture
def sqlite_file(settings: Settings) -> Path:
    path = settings.files_dir / "demo.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
    con.close()
    return path


def _second_user(client: TestClient, make_user: Callable[..., User], username: str = "luis") -> TestClient:
    make_user(username, USER_PASSWORD, "user")
    other = TestClient(client.app, base_url="https://testserver")
    do_login(other, username, USER_PASSWORD)
    return other


# --- engines -----------------------------------------------------------------------------------------------------


def test_engines_require_session(client: TestClient) -> None:
    assert client.get("/api/v1/engines").status_code == 401


def test_migration_type_choices_require_session(client: TestClient) -> None:
    url = "/api/v1/engines/migration/type-choices"
    assert client.get(url, params={"source": "oracle", "target": "mariadb"}).status_code == 401


def test_migration_type_choices(user_client: TestClient) -> None:
    """util_bbdd 6.0.0 (G59): tipos con alternativas al migrar entre dos motores."""
    url = "/api/v1/engines/migration/type-choices"
    choices = user_client.get(url, params={"source": "MariaDB", "target": "oracle"}).json()

    datetime = next(c for c in choices if c["source_type"] == "DATETIME")
    assert datetime["default"] == "DATE" and "TIMESTAMP" in datetime["alternatives"]
    assert datetime["code"] and datetime["reason"]
    assert user_client.get(url, params={"source": "mysql", "target": "mariadb"}).json() == []
    assert user_client.get(url, params={"source": "oracle", "target": "oracle"}).status_code == 404


def test_migration_type_choices_by_target_version(user_client: TestClient) -> None:
    """util_bbdd 9.1.0: ``min_version`` por alternativa y ``target_version`` para quitar las que no tiene."""
    url = "/api/v1/engines/migration/type-choices"
    every = user_client.get(url, params={"source": "postgresql", "target": "mariadb"}).json()
    uuid = next(c for c in every if c["source_type"] == "UUID")
    assert dict(zip(uuid["alternatives"], uuid["min_version"], strict=True))["UUID"] == "10.7"

    old = user_client.get(url, params={"source": "postgresql", "target": "mariadb", "target_version": "10.6"}).json()
    assert all("UUID" not in c["alternatives"] for c in old if c["source_type"] == "UUID")
    bad = user_client.get(url, params={"source": "postgresql", "target": "mariadb", "target_version": "diez"})
    assert bad.status_code == 422


def test_migration_type_choices_by_oracle_max_string_size(user_client: TestClient) -> None:
    """util_bbdd 9.2.0 (W-4 de la ola 16): con 4000 no se ofrece VARCHAR2(32767 CHAR); con 32767 no hay claves de
    texto desbordado (NVARCHAR(>2000)), que con EXTENDED no acaban en NCLOB."""
    url = "/api/v1/engines/migration/type-choices"

    def alternatives(source: str, size: str | None) -> dict[str, list[str]]:
        params = {"source": source, "target": "oracle"} | ({"oracle_max_string_size": size} if size else {})
        return {c["source_type"]: c["alternatives"] for c in user_client.get(url, params=params).json()}

    assert "VARCHAR2(32767 CHAR)" in alternatives("mariadb", None)["TEXT"]
    assert alternatives("mariadb", "4000")["TEXT"] == ["VARCHAR2(4000 CHAR)"]
    assert "VARCHAR2(32767 CHAR)" in alternatives("mariadb", "32767")["TEXT"]
    assert "NVARCHAR(>2000)" in alternatives("sqlserver", "4000")
    assert "NVARCHAR(>2000)" not in alternatives("sqlserver", "32767")
    bad = user_client.get(url, params={"source": "mariadb", "target": "oracle", "oracle_max_string_size": "8000"})
    assert bad.status_code == 422


def test_migration_fallback_choices(user_client: TestClient) -> None:
    """util_bbdd 9.1.0 (W-2 de la ola 16): tipo real de number_fallback y numeric_fallback por destino."""
    url = "/api/v1/engines/migration/fallback-choices"
    assert user_client.get(url, params={"target": "mariadb"}).status_code == 200
    mariadb = user_client.get(url, params={"target": "MariaDB"}).json()
    postgres = user_client.get(url, params={"target": "postgresql"}).json()

    def numeric(items: list[dict[str, str]]) -> str:
        return next(i["target_type"] for i in items if i["value"] == "NUMERIC")

    assert numeric(mariadb["number_fallback"]) == "DECIMAL(65,30)"
    assert numeric(postgres["number_fallback"]) == "NUMERIC"
    assert mariadb["number_fallback"][0]["value"] == "DOUBLE"
    assert mariadb["numeric_fallback"][0]["value"] == "DECIMAL(38,10)"
    assert user_client.get(url, params={"target": "sqlite"}).status_code == 404


def test_migration_fallback_choices_require_session(client: TestClient) -> None:
    url = "/api/v1/engines/migration/fallback-choices"
    assert client.get(url, params={"target": "mariadb"}).status_code == 401


def test_fallback_choices_match_migrate_params() -> None:
    """Los valores de util_bbdd son los ``Literal`` que acepta ``migrate_plan`` (si cambian, la web debe seguirlos)."""
    from typing import get_args

    from app.domain.runs.operations import MigratePlanParams
    from app.integrations.util_bbdd.catalog import migration_fallback_choices

    fields = MigratePlanParams.model_fields
    for target in ("mariadb", "mysql", "oracle", "postgresql", "sqlserver"):
        choices = migration_fallback_choices(target)
        for name in ("number_fallback", "numeric_fallback"):
            values = [c.value for c in getattr(choices, name)]
            assert set(values) == set(get_args(fields[name].annotation)), (target, name)
            assert values[0] == fields[name].default, (target, name)


def test_engine_catalog_and_detail(user_client: TestClient) -> None:
    engines = user_client.get("/api/v1/engines").json()
    detail = user_client.get("/api/v1/engines/PostgreSQL").json()

    assert len(engines) == 7
    pg = next(e for e in engines if e["db_type"] == "postgresql")
    assert pg["capabilities"] == {
        "async_supported": True,
        "migrate_source": True,
        "migrate_target": True,
        "readiness": True,
        "documentation": True,
        "graphs": True,
        "compare": True,
        "dump": True,
        "dump_constraints": True,
        "bulk": True,
    }
    assert detail["default_port"] == 5432
    params = {p["name"]: p for p in detail["params"]}
    assert params["password"]["kind"] == "secret"
    assert params["host"] == {**params["host"], "required": True, "kind": "host"}
    assert params["tls_mode"]["options"][0] == {"value": "disable", "label": "Sin cifrado"}
    assert user_client.get("/api/v1/engines/db2").status_code == 404


def test_engine_params_follow_the_request_language(user_client: TestClient) -> None:
    """W-16.1 (G78): grupos, etiquetas, ayuda, unidades, rangos y reglas de ``get_connection_spec``, en el idioma de
    ``Accept-Language``."""
    es = user_client.get("/api/v1/engines/postgresql").json()
    en = user_client.get("/api/v1/engines/postgresql", headers={"Accept-Language": "en-GB,en;q=0.9"}).json()

    assert [g["code"] for g in es["groups"]][:3] == ["target", "auth", "tls"]
    assert {g["code"]: g["label"] for g in en["groups"]}["tls"] == "Encryption"
    timeout = {p["name"]: p for p in en["params"]}["connect_timeout"]
    assert {k: timeout[k] for k in ("group", "level", "unit", "min", "label")} == {
        "group": "timeouts",
        "level": "basic",
        "unit": "s",
        "min": 0,
        "label": "Connection timeout",
    }
    assert {p["name"]: p for p in es["params"]}["connect_timeout"]["label"] != timeout["label"]
    oracle = user_client.get("/api/v1/engines/oracle").json()
    assert {"kind": "one_of", "params": ["dsn", "service_name", "sid"], "when": {}, "values": []} in oracle["rules"]


@pytest.mark.parametrize(
    ("change", "code", "fragment"),
    [
        ({"sslmode": "require"}, "connections.param_renamed", "tls_mode"),
        ({"dbname": "app"}, "connections.param_renamed", "database"),
        ({"options": "-c search_path=x"}, "connections.param_removed", "options"),
        ({"connect_timeout": -1}, "connections.param_range", "connect_timeout"),
    ],
)
def test_old_names_and_out_of_range_values_are_explained(
    user_client: TestClient, change: dict[str, object], code: str, fragment: str
) -> None:
    """Una pestaña abierta durante el despliegue envía nombres de util_bbdd 7.x: 422 con el nombre nuevo."""
    response = user_client.post("/api/v1/connections", json={**PG, "params": {**PG["params"], **change}})

    assert response.status_code == 422, response.text
    assert response.json()["code"] == code
    assert fragment in response.json()["detail"]


# --- CRUD y permisos ---------------------------------------------------------------------------------------------


def test_create_list_get_without_secret(user_client: TestClient, db: Session, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    created = user_client.post("/api/v1/connections", json=PG)

    assert created.status_code == 201, created.text
    body = created.json()
    assert body["has_password"] is True
    assert body["read_only"] is True
    assert body["visibility"] == "private"
    assert body["editable"] is True
    assert SECRET not in created.text
    assert SECRET not in user_client.get(f"/api/v1/connections/{body['id']}").text
    assert [c["name"] for c in user_client.get("/api/v1/connections").json()["items"]] == ["Ventas"]
    row = db.scalars(select(Connection)).one()
    assert row.secret_enc is not None and SECRET not in row.secret_enc
    assert SECRET not in str(row.params)
    assert SECRET not in caplog.text
    assert SECRET not in " ".join(str(e.details) for e in db.scalars(select(AuditEntry)).all())


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"db_type": "db2"}, 404),
        ({"params": {**PG["params"], "nope": 1}}, 422),
        ({"params": {"host": "x"}}, 422),
        ({"params": {**PG["params"], "password": "x"}}, 422),
        ({"name": ""}, 422),
        ({"visibility": "shared"}, 403),
    ],
)
def test_create_rejects(user_client: TestClient, change: dict[str, object], status: int) -> None:
    response = user_client.post("/api/v1/connections", json={**PG, **change})

    assert response.status_code == status, response.text


ORACLE = {
    "name": "Ventas Oracle",
    "db_type": "oracle",
    "params": {"host": "ora.corp.local", "port": 2484, "service_name": "VENTAS", "user": "lector"},
    "password": SECRET,
}


def test_util_bbdd_8_1_parameters_are_accepted(user_client: TestClient) -> None:
    """util_bbdd 8.1.0: tiempos de sesión en MySQL/MariaDB y ``tls_ca`` de Oracle (modo thin, el de por defecto)."""
    mysql = {"host": "db", "user": "lector", "database": "ventas", "query_timeout": 30, "lock_timeout": 10}
    created = user_client.post("/api/v1/connections", json={**PG, "db_type": "mysql", "params": mysql})
    oracle = {**ORACLE["params"], "tls_mode": "verify-full", "tls_ca": "certs/ca.pem"}
    created_oracle = user_client.post("/api/v1/connections", json={**ORACLE, "params": oracle})

    assert created.status_code == 201, created.text
    assert {k: created.json()["params"][k] for k in ("query_timeout", "lock_timeout")} == {
        "query_timeout": 30,
        "lock_timeout": 10,
    }
    assert created_oracle.status_code == 201, created_oracle.text
    assert created_oracle.json()["params"]["tls_ca"] == "certs/ca.pem"


def test_oracle_tls_ca_is_rejected_in_thick_mode(user_client: TestClient) -> None:
    """La regla ``applies_when`` de util_bbdd 8.1.0: en thick la CA va en el wallet de ``sqlnet.ora``."""
    params = {**ORACLE["params"], "oracle_client_mode": "thick", "oracle_client_path": "ic", "tls_ca": "ca.pem"}
    response = user_client.post("/api/v1/connections", json={**ORACLE, "params": params})

    assert response.status_code == 422, response.text
    assert "tls_ca" in response.json()["detail"]


@pytest.mark.parametrize(
    ("tls", "field", "text"),
    [
        ({"tls_ca": "ca.pem"}, "tls_mode", "«tls_ca» no protege la conexión"),
        ({"tls_mode": "disable", "tls_ca": "ca.pem"}, "tls_mode", "«disable»"),
        ({"tls_mode": "verify-ca", "tls_key": "k.pem"}, "tls_cert", "necesita también «tls_cert»"),
    ],
)
def test_tls_files_that_do_not_protect_are_rejected(
    user_client: TestClient, tls: dict[str, str], field: str, text: str
) -> None:
    """util_bbdd 11.0.0: antes se guardaban y la conexión seguía sin validar el certificado, solo con un aviso."""
    response = user_client.post("/api/v1/connections", json={**PG, "params": {**PG["params"], **tls}})

    assert response.status_code == 422, response.text
    error = response.json()["errors"][0]
    assert error["loc"] == ["body", "params", field]
    assert text in error["msg"]


def test_missing_required_param_points_to_util_bbdd_message(user_client: TestClient) -> None:
    response = user_client.post("/api/v1/connections", json={**PG, "params": {"host": "db", "database": "x"}})

    assert response.status_code == 422
    assert "user" in response.json()["detail"]


def test_duplicate_name_conflicts(user_client: TestClient) -> None:
    user_client.post("/api/v1/connections", json=PG)

    assert user_client.post("/api/v1/connections", json={**PG, "name": "ventas"}).status_code == 409


def test_private_connection_of_other_user_is_404(user_client: TestClient, make_user: Callable[..., User]) -> None:
    connection_id = user_client.post("/api/v1/connections", json=PG).json()["id"]
    other = _second_user(user_client, make_user)

    assert other.get(f"/api/v1/connections/{connection_id}").status_code == 404
    assert other.patch(f"/api/v1/connections/{connection_id}", json={"name": "x"}).status_code == 404
    assert other.delete(f"/api/v1/connections/{connection_id}").status_code == 404
    assert other.post(f"/api/v1/connections/{connection_id}/test").status_code == 404
    assert other.get(f"/api/v1/connections/{connection_id}/readiness").status_code == 404
    assert other.get("/api/v1/connections").json()["total"] == 0


def test_shared_connection_visible_but_read_only_for_users(
    admin_client: TestClient, make_user: Callable[..., User]
) -> None:
    shared = admin_client.post("/api/v1/connections", json={**PG, "visibility": "shared"}).json()
    ana = _second_user(admin_client, make_user, "ana")

    seen = ana.get(f"/api/v1/connections/{shared['id']}")
    assert seen.status_code == 200
    assert seen.json()["editable"] is False
    assert SECRET not in seen.text
    assert ana.patch(f"/api/v1/connections/{shared['id']}", json={"name": "mía"}).status_code == 403
    assert ana.delete(f"/api/v1/connections/{shared['id']}").status_code == 403
    own = ana.post("/api/v1/connections", json=PG).json()
    assert ana.patch(f"/api/v1/connections/{own['id']}", json={"visibility": "shared"}).status_code == 403


def test_admin_cannot_see_private_connections_of_others(
    user_client: TestClient, make_user: Callable[..., User]
) -> None:
    connection_id = user_client.post("/api/v1/connections", json=PG).json()["id"]
    make_user("jefa", USER_PASSWORD, "admin")
    admin = TestClient(user_client.app, base_url="https://testserver")
    do_login(admin, "jefa", USER_PASSWORD)

    assert admin.get(f"/api/v1/connections/{connection_id}").status_code == 404


def test_update_keeps_password_when_omitted_and_resets_last_test(user_client: TestClient, db: Session) -> None:
    connection_id = user_client.post("/api/v1/connections", json=PG).json()["id"]
    row = db.get(Connection, connection_id)
    assert row is not None
    before = row.secret_enc
    row.last_test_ok = True
    db.commit()

    response = user_client.patch(
        f"/api/v1/connections/{connection_id}", json={"params": {**PG["params"], "port": 5433}, "read_only": False}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["params"]["port"], body["has_password"], body["read_only"], body["last_test_ok"]) == (
        5433,
        True,
        False,
        None,
    )
    db.expire_all()
    assert db.get(Connection, connection_id).secret_enc == before  # type: ignore[union-attr]


def test_delete_connection(user_client: TestClient) -> None:
    connection_id = user_client.post("/api/v1/connections", json=PG).json()["id"]

    assert user_client.delete(f"/api/v1/connections/{connection_id}").status_code == 204
    assert user_client.get(f"/api/v1/connections/{connection_id}").status_code == 404


def test_connections_require_session(client: TestClient) -> None:
    csrf = client.get("/api/v1/auth/csrf").json()["csrf_token"]

    assert client.get("/api/v1/connections").status_code == 401
    assert client.post("/api/v1/connections", json=PG, headers={"X-CSRF-Token": csrf}).status_code == 401


# --- prueba y readiness ------------------------------------------------------------------------------------------


def test_real_sqlite_test_and_readiness_in_subprocess(user_client: TestClient, sqlite_file: Path) -> None:
    connection_id = user_client.post(
        "/api/v1/connections", json={"name": "Demo", "db_type": "sqlite", "params": {"database": sqlite_file.name}}
    ).json()["id"]

    tested = user_client.post(f"/api/v1/connections/{connection_id}/test").json()
    report = user_client.get(f"/api/v1/connections/{connection_id}/readiness").json()

    assert tested["ok"] is True, tested
    assert tested["server_version"]
    assert tested["error"] is None
    assert report["supported"] is True and report["dynamic"] is True
    assert {f["param"] for f in report["findings"]} >= {"journal_mode"}
    assert user_client.get(f"/api/v1/connections/{connection_id}").json()["last_test_ok"] is True


def test_readiness_in_the_request_language_with_categories_and_purposes(
    user_client: TestClient, sqlite_file: Path
) -> None:
    """W-16.3 (G80/G81): recomendaciones en el idioma de ``Accept-Language`` y cada hallazgo con su comprobación,
    categoría y propósitos."""
    connection_id = user_client.post(
        "/api/v1/connections", json={"name": "Demo", "db_type": "sqlite", "params": {"database": sqlite_file.name}}
    ).json()["id"]
    url = f"/api/v1/connections/{connection_id}/readiness"

    es = user_client.get(url).json()
    en = user_client.get(url, headers={"Accept-Language": "en"}).json()

    assert es["reason"] is None and es["detail"] is None
    journal = {f["param"]: f for f in en["findings"]}["journal_mode"]
    assert journal["check"].startswith("sqlite.") and journal["code"]
    assert journal["category"] in {"connection", "pool", "server", "session", "privileges", "storage"}
    assert set(journal["purposes"]) <= {"read", "write", "bulk"} and journal["purposes"]
    es_texts = {f["check"]: f["recommendation"] for f in es["findings"] if f["recommendation"]}
    en_texts = {f["check"]: f["recommendation"] for f in en["findings"] if f["recommendation"]}
    assert es_texts.keys() == en_texts.keys() and es_texts != en_texts


def test_engine_readiness_checks_without_connecting(user_client: TestClient) -> None:
    """W-16.3 (G82): catálogo de comprobaciones por motor, con qué y por qué en el idioma de la petición."""
    es = user_client.get("/api/v1/engines/postgresql/readiness-checks").json()
    en = user_client.get("/api/v1/engines/PostgreSQL/readiness-checks", headers={"Accept-Language": "en"}).json()

    assert [c["id"] for c in es] == [c["id"] for c in en] and len(es) > 5
    temp = {c["id"]: c for c in en}["postgresql.temp_tables_privilege"]
    assert (temp["privilege"], temp["dynamic"], temp["purposes"]) == ("TEMP", True, ["bulk"])
    assert temp["what"] != {c["id"]: c for c in es}["postgresql.temp_tables_privilege"]["what"]
    assert user_client.get("/api/v1/engines/db2/readiness-checks").status_code == 404


def test_missing_sqlite_file_fails_with_sanitized_error(user_client: TestClient, settings: Settings) -> None:
    connection_id = user_client.post(
        "/api/v1/connections", json={"name": "Nada", "db_type": "sqlite", "params": {"database": "no/existe.db"}}
    ).json()["id"]

    tested = user_client.post(f"/api/v1/connections/{connection_id}/test").json()

    assert tested["ok"] is False
    assert tested["error"]["code"] == "connection_failed"
    assert str(settings.files_dir) not in str(tested)


def test_target_not_in_allowlist_is_not_contacted(user_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*_: object, **__: object) -> None:
        raise AssertionError("no debe conectar")

    monkeypatch.setattr(probe, "check_connection", fail)
    connection_id = user_client.post(
        "/api/v1/connections", json={**PG, "params": {**PG["params"], "host": "10.1.2.3"}}
    ).json()["id"]

    tested = user_client.post(f"/api/v1/connections/{connection_id}/test").json()

    assert tested["error"]["code"] == "not_allowed"
    assert "lista de destinos permitidos" in tested["error"]["message"]


def test_oracle_dsn_checks_every_host_and_rejects_a_proxy(
    user_client: TestClient, monkeypatch: pytest.MonkeyPatch, db: Session
) -> None:
    def fail(*_: object, **__: object) -> None:
        raise AssertionError("no debe conectar")

    monkeypatch.setattr(probe, "check_connection", fail)
    db.add(AllowlistEntry(pattern="10.0.0.0/8", description=""))
    db.commit()
    several = {"user": "u", "dsn": "10.1.2.3:1521,192.0.2.7:1521/s"}
    body = {"name": "Ora", "db_type": "oracle", "params": several, "password": SECRET}
    connection_id = user_client.post("/api/v1/connections", json=body).json()["id"]
    url = f"/api/v1/connections/{connection_id}/test"
    assert user_client.post(url).json()["error"]["code"] == "not_allowed"

    with_proxy = "10.1.2.3:1521/s?https_proxy=192.0.2.7&https_proxy_port=80"
    rejected = user_client.post(
        "/api/v1/connections", json={**body, "name": "Proxy", "params": {"user": "u", "dsn": with_proxy}}
    )
    assert rejected.status_code == 422
    assert rejected.json()["errors"][0]["loc"] == ["body", "params", "dsn"]
    # Guardada antes de que se comprobara al guardar: tampoco conecta.
    stored = db.get(Connection, connection_id)
    assert stored is not None
    stored.params = {"user": "u", "dsn": with_proxy}
    db.commit()
    assert user_client.post(url).json()["error"]["code"] == "invalid_config"


def test_allowlisted_target_is_probed_with_decrypted_password(
    admin_client: TestClient, monkeypatch: pytest.MonkeyPatch, db: Session
) -> None:
    seen: dict[str, object] = {}

    def fake(db_type: str, conn_params: dict[str, object], *, timeout: float) -> probe.ConnectionCheck:
        seen.update(conn_params, db_type=db_type, timeout=timeout)
        return probe.ConnectionCheck(
            ok=False,
            duration_ms=5,
            server_version=None,
            error=probe.ProbeError("connection_failed", "OperationalError"),
        )

    monkeypatch.setattr(probe, "check_connection", fake)
    assert admin_client.post("/api/v1/admin/allowlist", json={"pattern": "10.0.0.0/8"}).status_code == 201
    connection_id = admin_client.post(
        "/api/v1/connections", json={**PG, "params": {**PG["params"], "host": "10.1.2.3"}}
    ).json()["id"]

    tested = admin_client.post(f"/api/v1/connections/{connection_id}/test").json()

    assert tested["error"] == {
        "code": "connection_failed",
        "message": service.ERROR_MESSAGES["connection_failed"].render("es"),
    }
    assert seen["password"] == SECRET
    assert seen["connect_timeout"] == 10
    assert seen["db_type"] == "postgresql"
    assert SECRET not in str(tested)
    entry = db.scalars(select(AuditEntry).where(AuditEntry.action == "connection.test")).one()
    assert (entry.outcome, entry.details) == ("failure", {"error": "connection_failed"})


def test_too_many_concurrent_probes(
    user_client: TestClient, sqlite_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "_PROBES", threading.BoundedSemaphore(1))
    service._PROBES.acquire()
    connection_id = user_client.post(
        "/api/v1/connections", json={"name": "Demo", "db_type": "sqlite", "params": {"database": sqlite_file.name}}
    ).json()["id"]

    assert user_client.post(f"/api/v1/connections/{connection_id}/test").status_code == 429


def test_shared_connection_can_be_tested_by_users(
    admin_client: TestClient, make_user: Callable[..., User], sqlite_file: Path
) -> None:
    shared = admin_client.post(
        "/api/v1/connections",
        json={"name": "Común", "db_type": "sqlite", "params": {"database": sqlite_file.name}, "visibility": "shared"},
    ).json()
    ana = _second_user(admin_client, make_user, "ana")

    assert ana.post(f"/api/v1/connections/{shared['id']}/test").json()["ok"] is True


# --- allowlist ---------------------------------------------------------------------------------------------------


def test_allowlist_is_admin_only(user_client: TestClient) -> None:
    assert user_client.get("/api/v1/admin/allowlist").status_code == 403
    assert user_client.post("/api/v1/admin/allowlist", json={"pattern": "*"}).status_code == 403


def test_allowlist_crud(admin_client: TestClient) -> None:
    created = admin_client.post("/api/v1/admin/allowlist", json={"pattern": "*.Corp.Local", "description": "LAN"})

    assert created.status_code == 201
    assert created.json()["pattern"] == "*.corp.local"
    assert admin_client.post("/api/v1/admin/allowlist", json={"pattern": "*.corp.local"}).status_code == 409
    assert admin_client.post("/api/v1/admin/allowlist", json={"pattern": "http://x"}).status_code == 422
    assert [e["pattern"] for e in admin_client.get("/api/v1/admin/allowlist").json()] == ["*.corp.local"]
    assert admin_client.delete(f"/api/v1/admin/allowlist/{created.json()['id']}").status_code == 204
    assert admin_client.delete(f"/api/v1/admin/allowlist/{created.json()['id']}").status_code == 404


# --- CLI ---------------------------------------------------------------------------------------------------------


def test_rotate_secrets_cli(
    user_client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    from cryptography.fernet import Fernet

    from app.core.config import get_settings
    from app.domain.connections.crypto import SecretBox

    user_client.post("/api/v1/connections", json=PG)
    new_key = Fernet.generate_key().decode()
    old_key = settings.fernet_keys.get_secret_value()  # type: ignore[union-attr]
    monkeypatch.setenv("UBW_FERNET_KEYS", f"{new_key},{old_key}")
    get_settings.cache_clear()
    monkeypatch.setattr("sys.stdin", io.StringIO(""))

    assert cli_main(["rotate-secrets"]) == 0

    db.expire_all()
    token = db.scalars(select(Connection.secret_enc)).one()
    assert token is not None
    assert SecretBox([new_key]).decrypt(token) == {"password": SECRET}


def test_unresolvable_host_is_connection_failed_not_allowlist(
    user_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.domain.connections import allowlist

    def no_dns(host: str) -> list[object]:
        raise OSError(f"no resuelve {host}")

    monkeypatch.setattr(allowlist, "resolve", no_dns)
    connection_id = user_client.post("/api/v1/connections", json=PG).json()["id"]

    tested = user_client.post(f"/api/v1/connections/{connection_id}/test").json()

    assert tested["error"]["code"] == "connection_failed"


@pytest.mark.parametrize("host", ["a" * 64 + ".example.test", "a..example.test"])
def test_an_invalid_host_name_is_connection_failed(user_client: TestClient, host: str) -> None:
    body = {**PG, "params": {**PG["params"], "host": host}}
    connection_id = user_client.post("/api/v1/connections", json=body).json()["id"]

    tested = user_client.post(f"/api/v1/connections/{connection_id}/test")

    assert tested.status_code == 200 and tested.json()["error"]["code"] == "connection_failed"


@pytest.mark.parametrize(("read_only", "ok"), [(True, False), (False, True)])
def test_a_missing_sqlite_file_is_only_created_when_writing_is_allowed(
    user_client: TestClient, settings: Settings, read_only: bool, ok: bool
) -> None:
    settings.files_dir.mkdir(parents=True, exist_ok=True)
    body = {"name": "Mal escrita", "db_type": "sqlite", "params": {"database": "nada.db"}, "read_only": read_only}
    connection_id = user_client.post("/api/v1/connections", json=body).json()["id"]

    tested = user_client.post(f"/api/v1/connections/{connection_id}/test").json()

    assert tested["ok"] is ok and (settings.files_dir / "nada.db").exists() is ok
    assert ok or tested["error"]["code"] == "connection_failed"


def test_editor_of_a_shared_connection_cannot_send_its_password_elsewhere(
    admin_client: TestClient, make_user: Callable[..., User], db: Session
) -> None:
    shared = admin_client.post("/api/v1/connections", json={**PG, "visibility": "shared"}).json()
    ana = _second_user(admin_client, make_user, "ana")
    grant(db, db.scalars(select(User).where(User.username == "ana")).one(), "connections.share")
    url = f"/api/v1/connections/{shared['id']}"
    moved = {**PG["params"], "host": "otro.corp.local"}  # type: ignore[dict-item]

    refused = ana.patch(url, json={"params": moved})

    assert refused.status_code == 422 and refused.json()["code"] == "connections.password_new_target"
    assert ana.patch(url, json={"params": {**PG["params"], "database": "otra"}}).status_code == 200  # type: ignore[dict-item]
    assert ana.patch(url, json={"params": moved, "password": "otra-clave"}).status_code == 200
    assert admin_client.patch(url, json={"params": PG["params"]}).status_code == 200  # la propietaria


def test_owner_without_the_share_permission_edits_a_connection_already_shared(
    user_client: TestClient, user: User, db: Session
) -> None:
    grant(db, user, "connections.share")
    shared = user_client.post("/api/v1/connections", json={**PG, "visibility": "shared"}).json()
    grant(db, user)
    url = f"/api/v1/connections/{shared['id']}"

    assert user_client.patch(url, json={"description": "nueva", "visibility": "shared"}).status_code == 200
    assert user_client.patch(url, json={"visibility": "private"}).status_code == 200
    assert user_client.patch(url, json={"visibility": "shared"}).status_code == 403


def test_an_id_that_does_not_fit_in_sqlite_is_404(user_client: TestClient) -> None:
    response = user_client.get(f"/api/v1/connections/{2**64}")

    assert response.status_code == 404 and response.json()["code"] == "http_404"
