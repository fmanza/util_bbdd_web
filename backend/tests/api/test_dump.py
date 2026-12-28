"""Fase 8: volcado de datos con util_bbdd real entre dos SQLite (apto para el CI) y reglas de ADR-009.

Vista previa (orden por FK, ciclos, filas, avisos), volcado añadiendo y vaciando, rechazos aislados, errores sin
datos de filas, ``preview_changed`` y las reglas al encolar (permiso + owner, caducidad, destino ``read_only``,
confirmaciones, sin dos volcados a la vez, sin relanzar; en curso se cancela entre lotes desde la 1.4.0).
"""

from __future__ import annotations

import sqlite3
import zipfile
from collections.abc import Callable
from datetime import timedelta
from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.ulid import new_ulid
from app.db.models import AuditEntry, Connection, Run, User, utcnow
from app.jobs.worker import Worker
from app.workspace.layout import run_dir
from tests.api.test_projects import login_as, new_project
from tests.api.test_runs import wait_for, worker  # noqa: F401  (fixture)
from tests.conftest import grant

SCHEMA = """
CREATE TABLE clientes (id INTEGER PRIMARY KEY, nombre TEXT NOT NULL);
CREATE TABLE pedidos (id INTEGER PRIMARY KEY, cliente_id INTEGER REFERENCES clientes(id), total NUMERIC);
CREATE TABLE lineas (id INTEGER PRIMARY KEY, pedido_id INTEGER REFERENCES pedidos(id));
CREATE TABLE a (id INTEGER PRIMARY KEY, b_id INTEGER REFERENCES b(id));
CREATE TABLE b (id INTEGER PRIMARY KEY, a_id INTEGER REFERENCES a(id));
CREATE TABLE sueltas (id INTEGER PRIMARY KEY, v TEXT);
"""
# El origen admite un nombre nulo (el destino no): esa fila es rechazable. «secreto» no debe salir en ningún error.
DATA = """
INSERT INTO clientes VALUES (1, 'secreto'), (2, NULL);
INSERT INTO pedidos VALUES (10, 1, 5), (11, 1, 7);
INSERT INTO lineas VALUES (100, 10);
INSERT INTO a VALUES (1, NULL); INSERT INTO b VALUES (1, 1);
INSERT INTO sueltas VALUES (1, 'x');
"""
TARGET = SCHEMA.replace("CREATE TABLE sueltas (id INTEGER PRIMARY KEY, v TEXT);", "")


def _db(settings: Settings, name: str, script: str) -> None:
    path = settings.files_dir / name
    path.unlink(missing_ok=True)
    con = sqlite3.connect(path)
    con.executescript(script)
    con.close()


def _rows(settings: Settings, table: str) -> list[tuple[Any, ...]]:
    con = sqlite3.connect(settings.files_dir / "destino.db")
    try:
        return list(con.execute(f"SELECT * FROM {table} ORDER BY id"))  # noqa: S608 (nombre fijo del test)
    finally:
        con.close()


@pytest.fixture
def project(user_client: TestClient, settings: Settings) -> dict[str, object]:
    _db(settings, "origen.db", SCHEMA.replace("nombre TEXT NOT NULL", "nombre TEXT") + DATA)
    _db(settings, "destino.db", TARGET + "INSERT INTO pedidos VALUES (99, NULL, 1);")
    body = new_project(user_client)
    for alias, database, read_only in [
        ("origen", "origen.db", True), ("destino", "destino.db", False), ("lectura", "destino.db", True),
    ]:  # fmt: skip
        connection_id = user_client.post(
            "/api/v1/connections",
            json={"name": alias, "db_type": "sqlite", "params": {"database": database}, "read_only": read_only},
        ).json()["id"]
        response = user_client.post(
            f"/api/v1/projects/{body['id']}/connections", json={"connection_id": connection_id, "alias": alias}
        )
        assert response.status_code == 201, response.text
    return body


@pytest.fixture
def allowed(db: Session, user: User) -> User:
    grant(db, user, "data.write")
    db.commit()
    return user


def launch(client: TestClient, project_id: object, operation: str, **params: object) -> Any:
    return client.post(f"/api/v1/projects/{project_id}/runs", json={"operation": operation, "params": params})


def preview(
    client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    **params: object,
) -> str:
    body = {"source_connection": "origen", "target_connection": "destino", **params}
    response = launch(client, project["id"], "dump_preview", **body)
    assert response.status_code == 202, response.text
    run = wait_for(worker, db, response.json()["id"], timeout=120)
    assert run.status == "succeeded", (run.error_code, run.error_message)
    return run.id


def apply(
    client: TestClient, project: dict[str, object], preview_id: str, confirm: str = "destino", **extra: object
) -> Any:
    return launch(client, project["id"], "dump_apply", preview_run=preview_id, confirm=confirm, **extra)


# --- vista previa ------------------------------------------------------------------------------------------------


def test_preview_shows_order_cycles_rows_and_warnings(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
) -> None:
    run_id = preview(user_client, project, worker, db)

    body = user_client.get(f"/api/v1/runs/{run_id}/dump-preview").json()

    assert body["load_order"] == ["clientes", "sueltas", "pedidos", "lineas", "a", "b"]
    assert body["cycles"] == [["a", "b"]]
    tables = {t["table"]: t for t in body["tables"]}
    assert tables["sueltas"]["target_table"] is None
    assert (tables["pedidos"]["source_rows"], tables["pedidos"]["target_rows"]) == (2, 1)
    assert tables["a"]["in_cycle"] is True and tables["clientes"]["in_cycle"] is False
    assert body["truncate_target"] is False and body["constraints_managed"] is True


def test_preview_rejects_unknown_tables_and_accepts_any_case(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
) -> None:
    unknown = launch(
        user_client, project["id"], "dump_preview", source_connection="origen", target_connection="destino",
        tables="clientes, no_existe",
    ).json()["id"]  # fmt: skip
    run = wait_for(worker, db, unknown, timeout=120)
    ok = preview(user_client, project, worker, db, tables="LINEAS, pedidos ,Clientes")

    assert (run.status, run.error_code) == ("failed", "invalid_params")
    assert "no_existe" in str(run.error_message)
    assert user_client.get(f"/api/v1/runs/{ok}/dump-preview").json()["load_order"] == ["clientes", "pedidos", "lineas"]


# --- volcado -----------------------------------------------------------------------------------------------------


def test_dump_appends_isolates_rejects_and_reports(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
) -> None:
    preview_id = preview(user_client, project, worker, db, on_error="isolate")
    response = apply(user_client, project, preview_id)
    assert response.status_code == 202, response.text
    run = wait_for(worker, db, response.json()["id"], timeout=180)

    assert run.status == "succeeded", (run.error_code, run.error_message)
    assert "1 filas apartadas" in str(run.progress_message)
    result = user_client.get(f"/api/v1/runs/{run.id}/dump-result").json()
    # La vista previa calcula el mismo orden que util_bbdd (G29: sin API pública de vista previa).
    assert result["load_order"] == user_client.get(f"/api/v1/runs/{preview_id}/dump-preview").json()["load_order"]
    tables = {t["table"]: t for t in result["tables"]}
    assert tables["clientes"]["rows_rejected"] == 1
    assert tables["sueltas"]["status"] == "missing_target"
    assert result["report"] is True
    assert _rows(settings, "pedidos") == [(10, 1, 5), (11, 1, 7), (99, None, 1)]  # se añadió: sigue la 99
    paths = {a["path"] for a in user_client.get(f"/api/v1/runs/{run.id}").json()["artifacts"]}
    assert {"outputs/excel/volcado.xlsx", "outputs/rejects/rechazos.csv", "outputs/audit/volcado.jsonl",
            "outputs/dump/result.json"} <= paths  # fmt: skip
    entry = db.scalars(select(AuditEntry).where(AuditEntry.target_id == run.id)).one()
    details = entry.details or {}
    assert details["operation"] == "dump_apply"
    assert details["dump"] == {
        "preview_run": preview_id, "source_connection": "origen", "target_connection": "destino", "tables": None,
        "truncate_target": False, "on_error": "isolate",
    }  # fmt: skip


def test_dump_error_is_partial_and_never_shows_row_data(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
) -> None:
    preview_id = preview(user_client, project, worker, db)
    run = wait_for(worker, db, apply(user_client, project, preview_id).json()["id"], timeout=180)

    assert (run.status, run.error_code) == ("failed", "dump_partial")
    assert "clientes" in str(run.error_message)
    result = user_client.get(f"/api/v1/runs/{run.id}/dump-result").json()
    error = {t["table"]: t for t in result["tables"]}["clientes"]["error"]
    assert error and "NOT NULL" in error
    directory = run_dir(settings.workspace_dir, str(run.workspace_path))
    for name in ("outputs/dump/result.json", "run.json"):
        text = (directory / name).read_text(encoding="utf-8")
        assert "secreto" not in text and "[parameters" not in text, name


def test_truncate_needs_the_word_and_empties_the_target(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
) -> None:
    preview_id = preview(user_client, project, worker, db, truncate_target=True, on_error="isolate")

    missing = apply(user_client, project, preview_id)
    wrong = apply(user_client, project, preview_id, confirm_truncate="vaciar")
    ok = apply(user_client, project, preview_id, confirm_truncate="VACIAR")

    assert missing.status_code == wrong.status_code == 422 and "VACIAR" in wrong.text
    assert ok.status_code == 202, ok.text
    run = wait_for(worker, db, ok.json()["id"], timeout=180)
    assert run.status == "succeeded", (run.error_code, run.error_message)
    assert _rows(settings, "pedidos") == [(10, 1, 5), (11, 1, 7)]  # la 99 se borró al vaciar


def test_structure_change_after_preview_aborts_before_writing(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
) -> None:
    preview_id = preview(user_client, project, worker, db, on_error="isolate")
    con = sqlite3.connect(settings.files_dir / "destino.db")
    con.execute("ALTER TABLE pedidos DROP COLUMN total")
    con.close()

    run = wait_for(worker, db, apply(user_client, project, preview_id).json()["id"], timeout=180)

    assert (run.status, run.error_code) == ("failed", "preview_changed")
    assert _rows(settings, "pedidos") == [(99, None)]


# --- reglas al encolar -------------------------------------------------------------------------------------------


def test_apply_rules(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    user: User,
    make_user: Callable[..., User],
) -> None:
    preview_id = preview(user_client, project, worker, db)
    read_only = preview(user_client, project, worker, db, target_connection="lectura")

    assert apply(user_client, project, preview_id).status_code == 403  # sin permiso
    grant(db, user, "data.write")
    db.commit()
    assert apply(user_client, project, read_only, confirm="lectura").status_code == 422
    assert apply(user_client, project, preview_id, confirm="Destino").status_code == 422
    db.execute(update(Run).where(Run.id == preview_id).values(finished_at=utcnow() - timedelta(minutes=61)))
    db.commit()
    stale = apply(user_client, project, preview_id)
    assert stale.status_code == 422 and "60 minutos" in stale.text
    db.execute(update(Run).where(Run.id == preview_id).values(finished_at=utcnow()))
    db.commit()

    eva = login_as(user_client, make_user, "eva")
    user_client.post(f"/api/v1/projects/{project['id']}/members", json={"username": "eva", "role": "editor"})
    eva_user = db.scalar(select(User).where(User.username == "eva"))
    assert eva_user is not None
    grant(db, eva_user, "data.write")
    db.commit()
    not_owner = apply(eva, project, preview_id)
    assert not_owner.status_code == 403 and "propietario" in not_owner.text

    first = apply(user_client, project, preview_id)
    assert first.status_code == 202, first.text
    assert apply(user_client, project, preview_id).status_code == 409  # otro volcado sobre el mismo destino
    assert user_client.post(f"/api/v1/runs/{first.json()['id']}/relaunch").status_code == 409
    db.execute(update(Run).where(Run.id == first.json()["id"]).values(status="running"))
    db.commit()
    cancel = user_client.post(f"/api/v1/runs/{first.json()['id']}/cancel")  # entre lotes (util_bbdd 4.4.0, G1)
    assert cancel.status_code == 202 and cancel.json()["cancel_requested"] is True


def test_apply_rule_codes(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    allowed: User,
) -> None:
    """``code`` de cada regla al encolar, también vista previa inexistente, ilegible y motor del destino cambiado."""
    preview_id = preview(user_client, project, worker, db)
    noop = launch(user_client, project["id"], "noop").json()["id"]  # una ejecución sin vista previa de volcado

    def code(response: Any) -> str:
        assert response.status_code in (403, 409, 422), response.text
        return str(response.json()["code"])

    assert code(apply(user_client, project, new_ulid())) == "runs.preview_missing"
    assert code(apply(user_client, project, noop)) == "runs.preview_invalid"
    assert code(apply(user_client, project, preview_id, confirm="Destino")) == "runs.confirm_alias"
    target = db.scalars(select(Connection).where(Connection.name == "destino")).one()
    target.db_type = "postgresql"
    db.commit()
    changed = apply(user_client, project, preview_id)
    assert code(changed) == "runs.target_engine_changed" and changed.json()["errors"][0]["loc"][-1] == "preview_run"
    target.db_type = "sqlite"
    db.commit()
    first = apply(user_client, project, preview_id)
    assert first.status_code == 202, first.text
    assert code(apply(user_client, project, preview_id)) == "runs.dump.write_in_progress"


def test_catalog_and_permission(
    user_client: TestClient, user: User, make_user: Callable[..., User], db: Session
) -> None:
    operations = {o["name"]: o for o in user_client.get("/api/v1/operations").json()}
    admin = login_as(user_client, make_user, "jefa", role="admin")

    assert operations["dump_preview"]["form"] is True and operations["dump_apply"]["form"] is False
    assert "data.write" not in user_client.get("/api/v1/auth/me").json()["permissions"]
    role = admin.post("/api/v1/roles", json={"name": "Volcadores", "permissions": ["data.write"]}).json()
    assert admin.patch(f"/api/v1/users/{user.id}", json={"role_id": role["id"]}).json()["permissions"] == ["data.write"]


def test_sqlite_dates_stored_as_text_are_dumped(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
) -> None:
    """G33 (util_bbdd 4.4.0): SQLite guarda DATE como texto ISO y util_bbdd lo convierte al leer; sin aviso propio."""
    for name in ("origen.db", "destino.db"):
        con = sqlite3.connect(settings.files_dir / name)
        con.execute("CREATE TABLE altas (id INTEGER PRIMARY KEY, alta DATE)")
        if name == "origen.db":
            con.execute("INSERT INTO altas VALUES (1, '2026-01-01')")
        con.commit()
        con.close()
    preview_id = preview(user_client, project, worker, db, tables="altas")

    body = user_client.get(f"/api/v1/runs/{preview_id}/dump-preview").json()
    run = wait_for(worker, db, apply(user_client, project, preview_id).json()["id"], timeout=180)

    # Solo el aviso general de util_bbdd sobre el origen SQLite (W-B5); la web no añade uno propio de fechas.
    assert [w["code"] for w in body["warnings"]] == ["SQLITE_SOURCE"]
    assert "date_columns" not in body["tables"][0]
    assert run.status == "succeeded", (run.error_code, run.error_message)
    con = sqlite3.connect(settings.files_dir / "destino.db")
    try:
        assert list(con.execute("SELECT id, alta FROM altas")) == [(1, "2026-01-01")]
    finally:
        con.close()


# --- auditoría de la Fase 8 --------------------------------------------------------------------------------------


def _repoint(client: TestClient, project: dict[str, object], settings: Settings, alias: str = "destino") -> None:
    """Quita ``alias`` y lo asocia a otra conexión del mismo motor y con las mismas tablas (misma huella)."""
    _db(settings, "otro_destino.db", TARGET)
    connection_id = client.post(
        "/api/v1/connections",
        json={"name": "otra", "db_type": "sqlite", "params": {"database": "otro_destino.db"}, "read_only": False},
    ).json()["id"]
    assert client.delete(f"/api/v1/projects/{project['id']}/connections/{alias}").status_code == 204
    response = client.post(
        f"/api/v1/projects/{project['id']}/connections", json={"connection_id": connection_id, "alias": alias}
    )
    assert response.status_code == 201, response.text


def test_repointed_alias_is_rejected_on_enqueue_and_in_the_worker(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
) -> None:
    preview_id = preview(user_client, project, worker, db, on_error="isolate")
    queued = apply(user_client, project, preview_id)  # encolado antes del cambio
    assert queued.status_code == 202, queued.text

    _repoint(user_client, project, settings)
    refused = apply(user_client, project, preview_id)
    run = wait_for(worker, db, queued.json()["id"], timeout=120)

    assert refused.status_code == 422 and "ya no es la de la vista previa" in refused.text
    assert (run.status, run.error_code) == ("failed", "preview_changed")
    assert _rows(settings, "pedidos") == [(99, None, 1)]  # no se escribió nada


def test_dump_and_migration_exclude_each_other_on_the_same_target(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    allowed: User,
) -> None:
    from app.core.ulid import new_ulid

    preview_id = preview(user_client, project, worker, db)
    migration = Run(
        id=new_ulid(), project_id=int(str(project["id"])), user_id=allowed.id, operation="migrate_apply",
        params={"plan_run": new_ulid(), "target_connection": "destino", "mode": "apply"}, status="queued",
        phase="queued", created_at=utcnow(), workspace_path=None,
    )  # fmt: skip
    db.add(migration)
    db.commit()

    response = apply(user_client, project, preview_id)

    assert response.status_code == 409 and response.json()["code"] == "runs.dump.write_in_progress"


def test_server_side_copy_is_offered_and_off_by_default(user_client: TestClient, project: dict[str, object]) -> None:
    """Bloqueada en la 3.9.0; util_bbdd 9.6.0 comprueba que los dos lados son el mismo servidor."""
    operations = user_client.get("/api/v1/operations").json()
    dump = next(o for o in operations if o["name"] == "dump_preview")
    param = next(p for p in dump["params"] if p["name"] == "server_side_copy")
    assert param["default"] == "off"

    response = launch(
        user_client, project["id"], "dump_preview", source_connection="origen", target_connection="destino",
        server_side_copy="auto",
    )  # fmt: skip
    assert response.status_code in (200, 201, 202), response.text


def test_consistent_read_is_off_by_default_and_reaches_the_result(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    allowed: User,
) -> None:
    """util_bbdd 9.10.0: se elige en la vista previa y el volcado la hereda."""
    operations = user_client.get("/api/v1/operations").json()
    dump = next(o for o in operations if o["name"] == "dump_preview")
    param = next(p for p in dump["params"] if p["name"] == "read_consistency")
    assert param["default"] == "off"

    preview_id = preview(user_client, project, worker, db, read_consistency="snapshot")
    body = user_client.get(f"/api/v1/runs/{preview_id}/dump-preview").json()
    assert body["read_consistency"] == "snapshot"
    run = wait_for(worker, db, apply(user_client, project, preview_id).json()["id"], timeout=180)
    result = user_client.get(f"/api/v1/runs/{run.id}/dump-result").json()
    assert result["consistent_read"] == "single"


def test_worker_rechecks_permission_owner_and_read_only(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
) -> None:
    from app.db.models import Connection, ProjectConnection
    from app.domain.runs.operations import DumpApplyParams
    from app.jobs.context import JobContext, JobError
    from app.jobs.operations.dump import _recheck

    preview_id = preview(user_client, project, worker, db)
    run_id = apply(user_client, project, preview_id).json()["id"]
    run = db.get(Run, run_id)
    assert run is not None
    ctx = JobContext(
        run_id=run_id, project_id=int(str(project["id"])), operation="dump_apply", params=dict(run.params),
        run_dir=settings.workspace_dir, settings=settings,
    )  # fmt: skip

    def code() -> str:
        with pytest.raises(JobError) as info:
            _recheck(ctx, DumpApplyParams.model_validate(run.params))
        return f"{info.value.code}: {info.value.message}"

    assert _recheck(ctx, DumpApplyParams.model_validate(run.params))[1]["structure_hash"]
    link = db.scalars(select(ProjectConnection).where(ProjectConnection.alias == "destino")).one()
    connection = db.get(Connection, link.connection_id)
    assert connection is not None
    connection.read_only = True
    db.commit()
    assert code().startswith("forbidden: La conexión destino es de solo lectura")
    connection.read_only = False
    grant(db, allowed)
    db.commit()
    assert code().startswith("forbidden: El usuario ya no tiene permiso")


# --- constraints sin restaurar (G31, W-V3) -----------------------------------------------------------------------


def _interrupt(settings: Settings, db: Session, preview_id: str, dump: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    """Deja en ``work/`` del volcado su diario y su destino, como si el proceso hubiera muerto con las constraints
    desactivadas. SQLite no lleva diario en util_bbdd: para estos tests la web lo acepta como motor del diario."""
    import json

    from app.domain.runs import dumps

    monkeypatch.setitem(dumps._JOURNAL_ENGINES, "sqlite", "sqlite")  # type: ignore[index]
    preview_run = db.get(Run, preview_id)
    assert preview_run is not None and dump.workspace_path
    stored = json.loads((run_dir(settings.workspace_dir, preview_run.workspace_path) / dumps.PREVIEW_PATH).read_text())
    work = run_dir(settings.workspace_dir, dump.workspace_path) / "work"
    work.mkdir(parents=True, exist_ok=True)
    journal = {
        "format": "util_bbdd.dump_constraints_journal", "format_version": 1, "dialect": "sqlite", "schema": None,
        "created_at": "2026-10-27T08:00:00+00:00", "tables": ["clientes", "pedidos"], "constraints": [],
    }  # fmt: skip
    (work / "constraints_journal.json").write_text(json.dumps(journal), encoding="utf-8")
    target = {"alias": "destino", "connection_id": stored["target_connection_id"]}
    (work / "target.json").write_text(json.dumps(target), encoding="utf-8")


def test_interrupted_dump_blocks_writes_until_its_constraints_are_restored(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    preview_id = preview(user_client, project, worker, db)
    dump = wait_for(worker, db, apply(user_client, project, preview_id).json()["id"], timeout=180)
    assert user_client.get(f"/api/v1/runs/{dump.id}/dump-constraints").json()["pending"] is False
    _interrupt(settings, db, preview_id, dump, monkeypatch)

    pending = user_client.get(f"/api/v1/runs/{dump.id}/dump-constraints").json()
    assert pending["pending"] is True and pending["engine"] == "sqlite"
    assert (pending["tables"], pending["target_connection"], pending["restore_run"]) == (
        ["clientes", "pedidos"], "destino", None,
    )  # fmt: skip
    again = apply(user_client, project, preview(user_client, project, worker, db))
    assert again.status_code == 409 and "sin restaurar" in again.text
    purge = user_client.delete(f"/api/v1/runs/{dump.id}")
    assert purge.status_code == 409 and "sin restaurar" in purge.text
    from app.domain.runs.service import retention_candidates

    old_runs = retention_candidates(
        db, settings.model_copy(update={"run_retention_days": 1}), now=utcnow() + timedelta(days=9)
    )
    assert preview_id in {r.id for r in old_runs} and dump.id not in {r.id for r in old_runs}  # la retención la respeta

    restore = {"dump_run": dump.id, "confirm": "Destino"}
    assert launch(user_client, project["id"], "dump_restore", **restore).status_code == 422
    first = launch(user_client, project["id"], "dump_restore", **{**restore, "confirm": "destino"})
    assert first.status_code == 202, first.text
    assert launch(user_client, project["id"], "dump_restore", **{**restore, "confirm": "destino"}).status_code == 409
    assert user_client.get(f"/api/v1/runs/{dump.id}/dump-constraints").json()["restore_run"] == first.json()["id"]
    assert user_client.post(f"/api/v1/runs/{first.json()['id']}/relaunch").status_code == 409
    entry = db.scalars(select(AuditEntry).where(AuditEntry.target_id == first.json()["id"])).one()
    assert entry.details["dump_restore"] == {"dump_run": dump.id, "target_connection": "destino"}


def test_restore_rules(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    user: User,
    make_user: Callable[..., User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.db.models import Connection, ProjectConnection

    grant(db, user, "data.write")
    db.commit()
    preview_id = preview(user_client, project, worker, db)
    dump = wait_for(worker, db, apply(user_client, project, preview_id).json()["id"], timeout=180)
    restore = {"dump_run": dump.id, "confirm": "destino"}
    nothing = launch(user_client, project["id"], "dump_restore", **restore)
    assert nothing.status_code == 422 and "no tiene constraints pendientes" in nothing.text
    _interrupt(settings, db, preview_id, dump, monkeypatch)

    eva = login_as(user_client, make_user, "eva")
    user_client.post(f"/api/v1/projects/{project['id']}/members", json={"username": "eva", "role": "editor"})
    grant(db, db.scalars(select(User).where(User.username == "eva")).one(), "data.write")
    db.commit()
    assert launch(eva, project["id"], "dump_restore", **restore).status_code == 403  # no es owner
    link = db.scalars(select(ProjectConnection).where(ProjectConnection.alias == "destino")).one()
    connection = db.get(Connection, link.connection_id)
    assert connection is not None
    connection.read_only = True
    db.commit()
    read_only = launch(user_client, project["id"], "dump_restore", **restore)
    assert read_only.status_code == 422 and "solo lectura" in read_only.text
    connection.read_only = False
    grant(db, user)
    db.commit()
    assert launch(user_client, project["id"], "dump_restore", **restore).status_code == 403


def test_restore_job_and_automatic_restore(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """El worker encola la restauración de un volcado cuyo proceso murió; el job reactiva y deja ``restore.json``."""
    import json

    from util_bbdd.exceptions import InvalidArgumentError

    from app.domain.identity.audit import RequestContext
    from app.domain.runs.dumps import enqueue_automatic_restore
    from app.jobs.context import JobContext, JobError
    from app.jobs.operations import dump as job

    preview_id = preview(user_client, project, worker, db)
    dump = wait_for(worker, db, apply(user_client, project, preview_id).json()["id"], timeout=180)
    _interrupt(settings, db, preview_id, dump, monkeypatch)
    worker_ctx = RequestContext(ip=None, user_agent="worker")

    restore_id = enqueue_automatic_restore(db, dump.id, settings, ctx=worker_ctx)
    assert restore_id is not None
    assert enqueue_automatic_restore(db, dump.id, settings, ctx=worker_ctx) is None  # ya hay una en cola
    restore = db.get(Run, restore_id)
    assert restore is not None and restore.user_id == allowed.id
    assert restore.params == {"dump_run": dump.id, "confirm": "destino"}
    entry = db.scalars(select(AuditEntry).where(AuditEntry.target_id == restore_id)).one()
    assert entry.actor_user_id is None and entry.details is not None and entry.details["dump_restore"]["automatic"]

    journal = run_dir(settings.workspace_dir, dump.workspace_path or "") / "work" / "constraints_journal.json"
    outcome = {"status": "failed"}

    def fake_restore(target: Any, path: Any) -> dict[str, Any]:
        assert (target.db_type, path) == ("sqlite", journal)
        if outcome["status"] == "enabled":
            path.unlink()
        status = outcome["status"]
        return {"constraints": [{"table": "pedidos", "constraint": "fk", "status": status, "error": None}],
                "pending": path.exists()}  # fmt: skip

    monkeypatch.setattr(job, "restore_constraints", fake_restore)
    ctx = JobContext(
        run_id=restore_id, project_id=int(str(project["id"])), operation="dump_restore", params=dict(restore.params),
        run_dir=settings.workspace_dir / "restore", settings=settings,
    )  # fmt: skip
    with pytest.raises(JobError) as partial:
        job.run_restore(ctx)
    assert partial.value.code == "restore_partial" and "pedidos.fk" in partial.value.message.render("es")

    def other_database(target: Any, path: Any) -> dict[str, Any]:
        raise InvalidArgumentError("diario de ventas en srv1", code="DUMP_JOURNAL_DATABASE_MISMATCH")

    monkeypatch.setattr(job, "restore_constraints", other_database)
    with pytest.raises(JobError) as mismatch:
        job.run_restore(ctx)
    assert (mismatch.value.code, mismatch.value.message.key) == ("invalid_params", "jobs.dump.journal_other_database")
    assert journal.exists() and "srv1" not in mismatch.value.message.render("es")
    monkeypatch.setattr(job, "restore_constraints", fake_restore)
    outcome["status"] = "enabled"
    job.run_restore(ctx)
    written = json.loads((ctx.run_dir / job.RESTORE_PATH).read_text(encoding="utf-8"))
    assert written["pending"] is False and not journal.exists()
    assert user_client.get(f"/api/v1/runs/{dump.id}/dump-constraints").json()["pending"] is False


def test_preview_book_can_be_downloaded_and_has_no_row_data(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
) -> None:
    run_id = preview(user_client, project, worker, db, locale="en")

    body = user_client.get(f"/api/v1/runs/{run_id}/dump-preview").json()
    books = [a for a in user_client.get(f"/api/v1/runs/{run_id}").json()["artifacts"] if a["kind"] == "excel"]
    assert body["excel"] is True and [a["path"] for a in books] == ["outputs/excel/vista_previa_volcado.xlsx"]
    response = user_client.get(f"/api/v1/runs/{run_id}/artifacts/{books[0]['id']}")
    assert response.status_code == 200, response.text
    sheets = {ws.title: list(ws.iter_rows(values_only=True)) for ws in load_workbook(BytesIO(response.content))}
    order = sheets["Load order"]
    source, rows = order[0].index("Source Table"), order[0].index("Source Rows")
    assert [row[source] for row in order[1:]] == body["load_order"]
    assert [row[rows] for row in order[1:]] == [t["source_rows"] for t in body["tables"]]
    assert "secreto" not in str(sheets) and "tablas" not in str(sheets["Warnings"])


def test_preview_survives_without_its_book(
    user_client: TestClient, project: dict[str, object], db: Session, settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    import util_bbdd.dump
    from util_bbdd.dump import DumpReportError

    from app.integrations.util_bbdd.dump import DumpOptions, Endpoint, build_preview

    def broken(*_: object, **__: object) -> None:
        raise DumpReportError("disco lleno", output_path=settings.workspace_dir)

    monkeypatch.setattr(util_bbdd.dump, "write_dump_plan_excel", broken)
    source, target = (
        Endpoint("sqlite", {"database": str(settings.files_dir / f"{n}.db")}, None) for n in ("origen", "destino")
    )

    data = build_preview(source, target, DumpOptions(), outputs_dir=settings.workspace_dir / "x")

    assert data["excel"] is False and data["load_order"]


def test_dump_report_in_english(
    user_client: TestClient,
    project: dict[str, object],
    worker: Worker,  # noqa: F811
    db: Session,
    settings: Settings,
    allowed: User,
) -> None:
    preview_id = preview(user_client, project, worker, db, on_error="isolate", locale="en")
    response = apply(user_client, project, preview_id)
    assert response.status_code == 202, response.text
    run = wait_for(worker, db, response.json()["id"], timeout=180)
    assert run.status == "succeeded", (run.error_code, run.error_message)

    report = run_dir(settings.workspace_dir, str(run.workspace_path)) / "outputs/excel/volcado.xlsx"
    with zipfile.ZipFile(report) as xlsx:
        workbook = xlsx.read("xl/workbook.xml").decode("utf-8")
    assert 'name="Table Audit"' in workbook and 'name="Auditoría Tablas"' not in workbook
