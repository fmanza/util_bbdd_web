"""Web 3.15.0 (ADR-008): base de datos de destino, una escritura por base, borrar lo creado y crear la base.

Las bases del servidor se sustituyen (``run_isolated``): el flujo real está en ``tests/integration``.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.models import AuditEntry, Connection, ProjectConnection, Run, User
from app.i18n import Msg
from app.integrations.util_bbdd import databases as engine_databases
from app.integrations.util_bbdd.isolated import TaskError, TaskResult
from app.jobs.context import JobContext, JobError
from app.workspace.layout import run_dir
from tests.api import test_migrate as base
from tests.api.test_migrate import (
    PLAN,
    launch,
    report_file,
    seed_dry_run,
    seed_plan,
    seed_run,
    target_fingerprint,
)
from tests.api.test_projects import login_as, new_project
from tests.conftest import grant

Project = dict[str, object]
#: Fixtures de la Fase 7: proyecto con sus conexiones y usuario con ``ddl.apply``.
project = base.project
allowed = base.allowed


# --- base de datos de destino -------------------------------------------------------------------------------------


def test_dry_run_only_counts_for_its_database_and_confirmation_names_it(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    plan_id = seed_plan(db, settings, project, allowed)
    own = seed_dry_run(db, settings, project, allowed, plan_id)
    other = seed_dry_run(db, settings, project, allowed, plan_id, params={"target_database": "ventas"})

    def apply(dry: str, confirm: str, database: str | None = None) -> Any:
        return launch(
            user_client, project["id"], "migrate_apply", plan_run=plan_id, target_connection="destino", mode="apply",
            dry_run_run=dry, confirm=confirm, target_database=database,
        )  # fmt: skip

    for dry, database in ((own, "ventas"), (other, None), (other, "compras")):
        wrong = apply(dry, "destino", database)
        assert wrong.status_code == 422 and wrong.json()["code"] == "runs.migrate.dry_run_other_database"
    unnamed = apply(other, "destino", "ventas")
    assert unnamed.status_code == 422 and "«destino/ventas»" in unnamed.text
    # Elegir a mano la base de la conexión («d») es no elegir ninguna.
    assert apply(own, "destino/d", "d").status_code == 422
    assert apply(own, "destino", "d").status_code == 202
    assert apply(other, "destino/ventas", "ventas").status_code == 202, "otra base del mismo servidor"
    assert apply(other, "destino/ventas", "ventas").status_code == 409


def test_dry_run_is_void_if_the_connection_goes_elsewhere_or_has_no_fingerprint(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    plan_id = seed_plan(db, settings, project, allowed)
    dry = seed_dry_run(db, settings, project, allowed, plan_id)
    before = seed_dry_run(db, settings, project, allowed, plan_id, files=report_file(None))
    link = db.scalars(select(ProjectConnection).where(ProjectConnection.alias == "destino")).one()
    connection = db.get(Connection, link.connection_id)
    assert connection is not None

    def code(run: str) -> str:
        response = launch(
            user_client, project["id"], "migrate_apply", plan_run=plan_id, target_connection="destino", mode="apply",
            dry_run_run=run, confirm="destino",
        )  # fmt: skip
        assert response.status_code == 422, response.text
        return str(response.json()["code"])

    assert code(before) == "runs.migrate.dry_run_other_database"
    connection.params = {**connection.params, "host": "10.8.8.8"}
    db.commit()
    assert code(dry) == "runs.migrate.dry_run_other_database"


@pytest.mark.parametrize("name", ["", "a;b", 'a"b', "a'b", "a\nb", "x" * 129])
def test_target_database_name_is_checked(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User, name: str
) -> None:
    plan_id = seed_plan(db, settings, project, allowed)

    response = launch(
        user_client, project["id"], "migrate_apply", plan_run=plan_id, target_connection="destino", target_database=name
    )

    assert response.status_code == 422


def test_database_is_not_chosen_on_oracle(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    plan_id = seed_plan(db, settings, project, allowed, target_engine="oracle")
    connection = db.scalars(select(Connection).where(Connection.name == "destino-mysql")).one()
    connection.db_type = "oracle"
    db.commit()

    response = launch(
        user_client, project["id"], "migrate_apply", plan_run=plan_id, target_connection="destino", target_database="x"
    )

    assert response.status_code == 422 and response.json()["code"] == "runs.migrate.database_not_selectable"


# --- una escritura por base ---------------------------------------------------------------------------------------


def test_one_write_per_real_database_across_projects_and_schemas(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    """En MySQL el schema destino de un volcado es la base: bloquea la migración a esa y no a otra."""
    plan_id = seed_plan(db, settings, project, allowed)
    second = new_project(user_client, "Segundo")
    connection = db.scalars(select(Connection).where(Connection.name == "destino-mysql")).one()
    user_client.post(
        f"/api/v1/projects/{second['id']}/connections", json={"connection_id": connection.id, "alias": "otra"}
    )
    preview = seed_run(
        db, settings, project_id=int(str(second["id"])), user_id=allowed.id, operation="dump_preview",
        params={"source_connection": "otra", "target_connection": "otra", "target_schema": "ventas"},
    )  # fmt: skip
    dump = seed_run(
        db, settings, project_id=int(str(second["id"])), user_id=allowed.id, operation="dump_apply",
        params={"preview_run": preview}, status="running",
    )  # fmt: skip

    def dry_run(database: str | None) -> int:
        response = launch(
            user_client, project["id"], "migrate_apply", plan_run=plan_id, target_connection="destino",
            target_database=database,
        )  # fmt: skip
        if response.status_code == 202:
            user_client.post(f"/api/v1/runs/{response.json()['id']}/cancel")
        return int(response.status_code)

    assert dry_run("ventas") == 409
    assert dry_run(None) == 202 and dry_run("compras") == 202
    db.execute(update(Run).where(Run.id == dump).values(status="succeeded"))
    db.commit()
    assert dry_run("ventas") == 202


# --- borrar lo creado ---------------------------------------------------------------------------------------------


def seed_apply(
    db: Session, settings: Settings, project: Project, user: User, plan_id: str, *, report: bool = True,
    positions: list[int] | None = None, database: str | None = None, **overrides: Any,
) -> str:  # fmt: skip
    """Aplicación fallida con su informe; ``report=False`` imita una que murió antes de escribirlo."""
    files = overrides.pop("files", None)
    if files is None:
        target = target_fingerprint(db, settings, project, database=database)
        files = report_file(target, mode="apply", applied=1, applied_positions=positions or [1]) if report else {}
    return seed_dry_run(
        db, settings, project, user, plan_id, files=files, status=overrides.pop("status", "failed"),
        params={"mode": "apply", "target_database": database, "confirm": "destino"}, **overrides,
    )  # fmt: skip


def undo(client: TestClient, project: Project, apply_run: str, **params: object) -> Any:
    return launch(client, project["id"], "migrate_undo", apply_run=apply_run, **params)


def seed_undo_check(
    db: Session, settings: Settings, project: Project, user: User, apply_run: str, **overrides: Any
) -> str:
    params = {"apply_run": apply_run, "mode": "dry_run", "dry_run_run": None, "confirm": None}
    if "files" not in overrides:
        applied = db.get(Run, apply_run)
        assert applied is not None
        target = target_fingerprint(db, settings, project, database=applied.params.get("target_database"))
        overrides["files"] = {"outputs/plan/report.json": json.dumps({"dry_run": True, "target_fingerprint": target})}
    return seed_run(
        db, settings, project_id=int(str(project["id"])), user_id=user.id, operation="migrate_undo", params=params,
        **overrides,
    )  # fmt: skip


def test_undo_needs_permission_and_owner(
    user_client: TestClient,
    project: Project,
    db: Session,
    settings: Settings,
    allowed: User,
    make_user: Callable[..., User],
) -> None:
    applied = seed_apply(db, settings, project, allowed, seed_plan(db, settings, project, allowed))
    editor = login_as(user_client, make_user, "eva")
    user_client.post(f"/api/v1/projects/{project['id']}/members", json={"username": "eva", "role": "editor"})
    eva = db.scalars(select(User).where(User.username == "eva")).one()
    grant(db, eva, "ddl.apply")
    db.commit()

    not_owner = undo(editor, project, applied)
    grant(db, allowed)
    db.commit()
    no_permission = undo(user_client, project, applied)

    assert not_owner.status_code == 403 and "propietario" in not_owner.text
    assert no_permission.status_code == 403 and "Aplicar DDL" in no_permission.text


def test_undo_only_for_failed_or_cancelled_applies_that_created_something(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    plan_id = seed_plan(db, settings, project, allowed)

    def code(run: str) -> str:
        response = undo(user_client, project, run)
        assert response.status_code in {409, 422}, response.text
        return str(response.json()["code"])

    assert code(plan_id) == "runs.migrate.undo_run_invalid"
    assert code(seed_dry_run(db, settings, project, allowed, plan_id, status="failed")) == (
        "runs.migrate.undo_run_invalid"
    )
    assert code(seed_apply(db, settings, project, allowed, plan_id, status="succeeded")) == (
        "runs.migrate.undo_run_invalid"
    )
    nothing = seed_apply(
        db, settings, project, allowed, plan_id,
        files=report_file(target_fingerprint(db, settings, project), mode="apply", applied=0, applied_positions=[]),
    )  # fmt: skip
    assert code(nothing) == "runs.migrate.undo_nothing"
    assert code(seed_apply(db, settings, project, allowed, plan_id, report=False)) == "runs.migrate.undo_nothing"
    purged_plan = seed_plan(db, settings, project, allowed, stored=False)
    assert code(seed_apply(db, settings, project, allowed, purged_plan)) == "runs.migrate.undo_plan_gone"


def test_undo_needs_its_own_check_and_the_confirmation_and_is_audited(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    plan_id = seed_plan(db, settings, project, allowed)
    applied = seed_apply(db, settings, project, allowed, plan_id, database="ventas", age=timedelta(minutes=5))
    other = seed_apply(db, settings, project, allowed, plan_id, database="compras", age=timedelta(minutes=5))
    checked = seed_undo_check(db, settings, project, allowed, applied)
    old = seed_undo_check(db, settings, project, allowed, applied, age=timedelta(minutes=61))

    def drop(**params: object) -> Any:
        return undo(user_client, project, applied, **{"mode": "apply", "confirm": "destino/ventas", **params})

    assert drop().json()["code"] == "runs.migrate.undo_dry_run_required"
    for wrong in (seed_undo_check(db, settings, project, allowed, other), applied,
                  seed_undo_check(db, settings, project, allowed, applied, status="failed")):  # fmt: skip
        assert drop(dry_run_run=wrong).json()["code"] == "runs.migrate.undo_dry_run_required"
    assert drop(dry_run_run=old).json()["code"] == "runs.migrate.undo_dry_run_expired"
    assert drop(dry_run_run=checked, confirm="destino").json()["code"] == "runs.migrate.confirm_target"

    ok = drop(dry_run_run=checked)

    assert ok.status_code == 202, ok.text
    assert drop(dry_run_run=checked).status_code == 409, "una sola escritura sobre esa base"
    entry = db.scalars(select(AuditEntry).where(AuditEntry.target_id == ok.json()["id"])).one()
    assert (entry.details or {})["migration_undo"] == {
        "mode": "apply", "apply_run": applied, "dry_run_run": checked, "target_connection": "destino",
        "target_database": "ventas",
    }  # fmt: skip
    assert user_client.post(f"/api/v1/runs/{checked}/relaunch").status_code == 409


def test_undo_is_refused_if_the_connection_goes_elsewhere(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    applied = seed_apply(db, settings, project, allowed, seed_plan(db, settings, project, allowed))
    connection = db.scalars(select(Connection).where(Connection.name == "destino-mysql")).one()
    connection.params = {**connection.params, "database": "otra"}
    db.commit()

    response = undo(user_client, project, applied)

    assert response.status_code == 422 and response.json()["code"] == "runs.migrate.undo_other_target"


def test_undo_only_drops_where_the_list_was_shown(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    """Sin huella en la aplicación (anterior a la 3.15.0), la de la comprobación evita borrar en otra base."""
    from app.domain.runs.operations import MigrateUndoParams
    from app.jobs.operations.migrate import _recheck_undo

    old_report = report_file(None, mode="apply", applied=1)
    applied = seed_apply(db, settings, project, allowed, seed_plan(db, settings, project, allowed), files=old_report)
    checked = seed_undo_check(db, settings, project, allowed, applied)
    connection = db.scalars(select(Connection).where(Connection.name == "destino-mysql")).one()
    connection.params = {**connection.params, "database": "otra"}
    db.commit()

    response = undo(user_client, project, applied, mode="apply", confirm="destino", dry_run_run=checked)
    assert response.status_code == 422 and response.json()["code"] == "runs.migrate.undo_dry_run_required"

    run_id = seed_undo_check(db, settings, project, allowed, applied, status="running")
    run = db.get(Run, run_id)
    assert run is not None
    ctx = JobContext(
        run_id=run_id, project_id=int(str(project["id"])), operation="migrate_undo", params=dict(run.params),
        run_dir=run_dir(settings.workspace_dir, str(run.workspace_path)), settings=settings,
    )  # fmt: skip
    params = MigrateUndoParams(apply_run=applied, mode="apply", confirm="destino", dry_run_run=checked)
    with pytest.raises(JobError) as info:
        _recheck_undo(ctx, params)
    assert info.value.code == "target_changed"


def test_undo_works_with_runs_before_3_15_unless_the_connection_is_newer(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    """Las aplicaciones anteriores solo guardaron cuántas sentencias se aplicaron, no la base ni las posiciones."""
    plan_id = seed_plan(db, settings, project, allowed)
    old_report = report_file(None, mode="apply", applied=2, failed_position=3, error="1005")
    applied = seed_apply(db, settings, project, allowed, plan_id, files=old_report)

    response = undo(user_client, project, applied)

    assert response.status_code == 202, response.text
    user_client.post(f"/api/v1/runs/{response.json()['id']}/cancel")
    link = db.scalars(select(ProjectConnection).where(ProjectConnection.alias == "destino")).one()
    link.created_at = link.created_at + timedelta(days=1)
    db.commit()
    assert undo(user_client, project, applied).json()["code"] == "runs.migrate.undo_other_target"


def test_undo_is_refused_when_a_later_apply_created_the_same_tables(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    plan_id = seed_plan(db, settings, project, allowed)
    unrelated = seed_plan(db, settings, project, allowed, tables=[{**PLAN["tables"][0], "name": "facturas"}])
    applied = seed_apply(db, settings, project, allowed, plan_id, age=timedelta(minutes=30))
    seed_apply(db, settings, project, allowed, unrelated, status="succeeded", age=timedelta(minutes=20))
    seed_apply(db, settings, project, allowed, plan_id, database="ventas", age=timedelta(minutes=20))
    fp = target_fingerprint(db, settings, project)
    seed_apply(
        db, settings, project, allowed, plan_id, age=timedelta(minutes=20),
        files=report_file(fp, mode="apply", applied=0, applied_positions=[], conflicts=["clientes"]),
    )  # fmt: skip

    fine = undo(user_client, project, applied)
    assert fine.status_code == 202, "otras tablas, otra base o una que no llegó a crear nada no estorban"
    user_client.post(f"/api/v1/runs/{fine.json()['id']}/cancel")

    seed_apply(db, settings, project, allowed, plan_id, status="succeeded", age=timedelta(minutes=10))
    refused = undo(user_client, project, applied)
    assert refused.status_code == 409 and refused.json()["code"] == "runs.migrate.undo_superseded"


def test_worker_undo_recheck_recovers_the_positions_from_the_audit_file(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    from app.domain.runs.operations import MigrateUndoParams
    from app.jobs.operations.migrate import _recheck_undo

    def event(position: int, status: str) -> str:
        return json.dumps({"kind": "statement", "status": status, "attributes": {"position": position}})

    lines = [event(1, "ok"), event(2, "failed"), event(3, "ok"), '{"kind": "stat']
    plan_id = seed_plan(db, settings, project, allowed)
    applied = seed_apply(
        db, settings, project, allowed, plan_id, files={"outputs/audit/migracion.jsonl": "\n".join(lines)}
    )
    run_id = seed_undo_check(db, settings, project, allowed, applied, status="running")
    run = db.get(Run, run_id)
    assert run is not None
    ctx = JobContext(
        run_id=run_id, project_id=int(str(project["id"])), operation="migrate_undo", params=dict(run.params),
        run_dir=run_dir(settings.workspace_dir, str(run.workspace_path)), settings=settings,
    )  # fmt: skip
    params = MigrateUndoParams.model_validate(run.params)

    target, positions = _recheck_undo(ctx, params)

    assert positions == [1, 3] and (target.alias, target.database) == ("destino", None)
    grant(db, allowed)
    db.commit()
    with pytest.raises(JobError) as info:
        _recheck_undo(ctx, params)
    assert info.value.code == "forbidden"


def test_book_language_comes_from_the_plan_and_old_reports_have_no_book(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    plan_id = seed_plan(db, settings, project, allowed)
    old = seed_dry_run(db, settings, project, allowed, plan_id)
    failed = seed_dry_run(db, settings, project, allowed, plan_id, files=report_file("x", excel=False))

    assert base._recheck(db, settings, project, old).locale == "es", "un plan anterior a la 3.17.0"
    plan = db.get(Run, plan_id)
    assert plan is not None
    plan.params = {**plan.params, "locale": "en"}
    db.commit()
    assert base._recheck(db, settings, project, old).locale == "en"
    assert user_client.get(f"/api/v1/runs/{plan_id}/plan").json()["excel"] is None
    assert user_client.get(f"/api/v1/runs/{old}/migration-report").json()["excel"] is None
    assert user_client.get(f"/api/v1/runs/{failed}/migration-report").json()["excel"] is False


def test_reports_carry_the_confirmation_text(
    user_client: TestClient, project: Project, db: Session, settings: Settings, allowed: User
) -> None:
    plan_id = seed_plan(db, settings, project, allowed)
    reference = {"table": "pedidos", "constraint": "fk", "columns": ["c"], "ref_schema": "rh", "ref_table": "emp",
                 "ref_columns": ["id"], "reason": "table", "detail": "no existe"}  # fmt: skip
    fp = target_fingerprint(db, settings, project, database="ventas")
    files = report_file(fp, database="ventas", schema="ventas", missing_references=[reference])
    dry = seed_dry_run(db, settings, project, allowed, plan_id, params={"target_database": "ventas"}, files=files)
    applied = seed_apply(db, settings, project, allowed, plan_id)
    kept = [{"kind": "table", "name": "pedidos", "reason": "has_rows", "detail": "tiene filas"}]
    undone = {"dry_run": True, "schema": "d", "undone": [{"kind": "table", "name": "clientes"}], "kept": kept}
    checked = seed_undo_check(
        db, settings, project, allowed, applied, files={"outputs/plan/report.json": json.dumps(undone)}
    )

    report = user_client.get(f"/api/v1/runs/{dry}/migration-report").json()
    undo_report = user_client.get(f"/api/v1/runs/{checked}/undo-report").json()

    assert (report["database"], report["confirm_text"]) == ("ventas", "destino/ventas")
    assert report["missing_references"][0]["ref_schema"] == "rh"
    assert "target_fingerprint" not in report
    assert (undo_report["apply_run"], undo_report["confirm_text"]) == (applied, "destino")
    assert undo_report["schema_name"] == "d" and undo_report["kept"] == kept
    assert user_client.get(f"/api/v1/runs/{checked}/migration-report").status_code == 404
    assert user_client.get(f"/api/v1/runs/{dry}/undo-report").status_code == 404


# --- bases del servidor -------------------------------------------------------------------------------------------


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> dict[str, Any]:
    """Sustituye el proceso aislado: ``result`` es lo que devuelve y ``call``, lo último que se le pidió."""
    from app.domain.explorer import metadata

    state: dict[str, Any] = {"result": TaskResult([], None, 1), "call": None}

    def fake(target: str, kwargs: dict[str, Any], *, timeout: float) -> TaskResult:
        state["call"] = (target.split(":")[1], kwargs)
        result: TaskResult = state["result"]
        return result

    monkeypatch.setattr(engine_databases, "run_isolated", fake)
    prepared = {"host": "10.9.9.9", "user": "u", "password": "x", "database": "d"}
    monkeypatch.setattr("app.domain.runs.databases.connection_params", lambda *_: prepared)
    assert metadata.task_value(state["result"]) == []
    return state


def _url(project: Project, alias: str = "destino", tail: str = "") -> str:
    return f"/api/v1/projects/{project['id']}/connections/{alias}/databases{tail}"


def test_databases_of_the_server(
    user_client: TestClient, project: Project, allowed: User, server: dict[str, Any]
) -> None:
    rows = [{"name": "d", "current": True, "can_create": True}, {"name": "x", "current": False, "can_create": None}]
    server["result"] = TaskResult(rows, None, 1)
    listed = user_client.get(_url(project))
    options = {"can_create": None, "charsets": ["utf8mb4"], "default_charset": "utf8mb4", "default_collation": "c",
               "collations": [{"name": "c", "charset": "utf8mb4", "default": True}]}  # fmt: skip
    server["result"] = TaskResult(options, None, 1)
    got = user_client.get(_url(project, tail="/options"))

    assert listed.status_code == 200 and listed.json() == rows
    assert got.status_code == 200 and got.json() == options


def test_databases_are_for_whoever_can_apply(
    user_client: TestClient,
    project: Project,
    allowed: User,
    db: Session,
    make_user: Callable[..., User],
    server: dict[str, Any],
) -> None:
    editor = login_as(user_client, make_user, "eva")
    user_client.post(f"/api/v1/projects/{project['id']}/members", json={"username": "eva", "role": "editor"})
    outsider = login_as(user_client, make_user, "luis")
    grant(db, db.scalars(select(User).where(User.username == "eva")).one(), "ddl.apply")
    db.commit()

    for tail in ("", "/options"):
        assert editor.get(_url(project, tail=tail)).status_code == 403
        assert outsider.get(_url(project, tail=tail)).status_code == 404
        assert user_client.get(_url(project, "lectura", tail)).status_code == 403  # read_only
        assert user_client.get(_url(project, "no-esta", tail)).status_code == 404
    assert editor.post(_url(project), json={"name": "nueva"}).status_code == 403
    assert user_client.post(_url(project, "lectura"), json={"name": "nueva"}).status_code == 403
    grant(db, allowed)
    db.commit()
    assert user_client.get(_url(project)).status_code == 403
    assert user_client.post(_url(project), json={"name": "nueva"}).status_code == 403
    assert server["call"] is None


def test_database_is_created_and_audited(
    user_client: TestClient, project: Project, allowed: User, db: Session, server: dict[str, Any]
) -> None:
    created = {"name": "ventas", "charset": "utf8mb4", "collation": "utf8mb4_spanish_ci"}
    server["result"] = TaskResult(created, None, 1)

    response = user_client.post(_url(project), json={"name": "ventas", "collation": "utf8mb4_spanish_ci"})

    assert response.status_code == 201 and response.json() == created
    task, kwargs = server["call"]
    assert task == "create_task" and (kwargs["name"], kwargs["charset"]) == ("ventas", None)
    entry = db.scalars(select(AuditEntry).where(AuditEntry.action == "database.create")).one()
    assert entry.outcome == "success" and entry.details == {"connection": "destino", **created}


@pytest.mark.parametrize(
    ("code", "status", "key"),
    [
        ("MIGRATE_DATABASE_EXISTS", 409, "runs.database.exists"),
        ("MIGRATE_DATABASE_NOT_ALLOWED", 403, "runs.database.not_allowed"),
        ("MIGRATE_DATABASE_COMBINATION_INVALID", 422, "runs.database.combination_invalid"),
        ("MIGRATE_DATABASE_CREATE_FAILED", 502, "runs.database.create_failed"),
    ],
)
def test_rejected_databases_are_explained_and_audited(
    user_client: TestClient, project: Project, allowed: User, db: Session, server: dict[str, Any], code: str,
    status: int, key: str,
) -> None:  # fmt: skip
    server["result"] = TaskResult({"rejected": code, "reason": "disco lleno"}, None, 1)

    response = user_client.post(_url(project), json={"name": "ventas"})

    assert response.status_code == status and response.json()["code"] == key
    entry = db.scalars(select(AuditEntry).where(AuditEntry.action == "database.create")).one()
    assert entry.outcome == "failure" and (entry.details or {})["error"] == code


def test_unreachable_server_is_a_sanitized_error(
    user_client: TestClient, project: Project, allowed: User, server: dict[str, Any]
) -> None:
    server["result"] = TaskResult(None, TaskError("timeout", "TimeoutError", Msg("runs.unused")), 1)

    assert user_client.get(_url(project)).status_code == 504
    assert user_client.post(_url(project), json={"name": "ventas"}).status_code == 504


@pytest.mark.parametrize("name", ["", "1ventas", "ven tas", "ventas; DROP DATABASE d", "ven`tas", 'ven"tas', "año"])
def test_database_names_that_never_reach_the_server(
    user_client: TestClient, project: Project, allowed: User, server: dict[str, Any], name: str
) -> None:
    assert user_client.post(_url(project), json={"name": name}).status_code == 422
    assert server["call"] is None
