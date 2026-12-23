"""Web 3.15.0 contra los contenedores bench: crear la base, elegirla, fallar, deshacer y volver a aplicar (ADR-008)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from util_bbdd import SyncDatabaseManager

from app.integrations.util_bbdd.databases import create_task, databases_task, options_task
from app.integrations.util_bbdd.migrate import PlannerOptions, create_plan, restore_plan
from app.integrations.util_bbdd.migrate_target import (
    ApplyReport,
    DryRunTarget,
    TargetChangedError,
    apply_plan,
    undo_plan,
)
from tests.integration.test_bench_engines import PASSWORD
from tests.integration.test_bench_explorer import CHILD, PARENT, SCHEMAS, _ddl, _execute
from tests.integration.test_bench_explorer import _params as _bench_params
from tests.integration.test_bench_migrate import _drop, target_sheets

pytestmark = pytest.mark.integration

DATABASE = "ubw_it_315"
#: Origen, destino y charset y collation con los que se crea la base.
PAIRS = [
    ("postgresql", "mysql", "latin1", "latin1_spanish_ci"),
    ("postgresql", "mariadb", None, "utf8mb4_spanish_ci"),
    ("postgresql", "sqlserver", None, "Modern_Spanish_CI_AS"),
    ("mysql", "postgresql", "UTF8", None),
]


def _params(engine: str) -> dict[str, Any]:
    """En MySQL y MariaDB ``bench`` no puede crear bases: ``root``, con la misma clave, como util_bbdd."""
    params = _bench_params(engine)
    return {**params, "user": "root"} if engine in {"mysql", "mariadb"} else params


def _server(engine: str, sql: str, database: str | None = None) -> list[Any]:
    """Sentencia fuera de transacción (``CREATE``/``DROP DATABASE``) o consulta."""
    params = _params(engine) if database is None else {**_params(engine), "database": database}
    with SyncDatabaseManager(engine, params, use_pool=False) as manager:
        with manager.get_sqlalchemy_engine().connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            result = connection.execute(text(sql))
            return list(result) if result.returns_rows else []


@pytest.fixture(params=PAIRS, ids=lambda pair: f"{pair[0]}-{pair[1]}")
def pair(request: pytest.FixtureRequest) -> Iterator[tuple[str, str, str | None, str | None]]:
    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")
    source, target, *_ = request.param
    _server(target, f"DROP DATABASE IF EXISTS {DATABASE}")
    _drop(source)
    _execute(source, _ddl(source))
    yield request.param
    _drop(source)
    _server(target, f"DROP DATABASE IF EXISTS {DATABASE}")


def _child_plan(source: str, target: str, out: Path) -> Any:
    """Solo la tabla hija: su clave apunta a una que el plan no crea."""
    options = PlannerOptions(table_exclude=PARENT)
    create_plan(source, _params(source), schema=SCHEMAS[source], target_engine=target, options=options, outputs_dir=out)
    viewer = json.loads((out / "plan" / "plan.json").read_text("utf-8"))
    stored = json.loads((out / "plan" / "migration_plan.json").read_text("utf-8"))
    return restore_plan(stored, viewer["statements_hash"])


def _tables(engine: str, database: str) -> set[str]:
    schema = {"postgresql": "'public'", "sqlserver": "'dbo'"}.get(engine, "DATABASE()")
    rows = _server(engine, f"SELECT table_name FROM information_schema.tables WHERE table_schema = {schema}", database)
    return {str(row[0]).lower() for row in rows}


def test_create_choose_fail_undo_and_apply_again(pair: tuple[str, str, str | None, str | None], tmp_path: Path) -> None:
    source, target, charset, collation = pair
    params = _params(target)

    options = options_task(target, params)
    created = create_task(target, params, DATABASE, charset, collation)
    again = create_task(target, params, DATABASE, None, None)
    listed = {row["name"]: row for row in databases_task(target, params)}

    assert options["can_create"] is True and options["collations"]
    assert created["name"] == DATABASE and collation in (None, created["collation"])
    assert again["rejected"] == "MIGRATE_DATABASE_EXISTS"
    assert listed["bench"]["current"] and not listed[DATABASE]["current"]
    assert not {"mysql", "sys", "master", "template1"} & set(listed)

    plan = _child_plan(source, target, tmp_path / "plan")
    chosen = (target, {**params, "database": DATABASE})

    def run(folder: str, **kwargs: Any) -> ApplyReport:
        return apply_plan(plan, chosen, outputs_dir=tmp_path / folder, **kwargs)

    dry = run("dry", mode="dry_run")
    assert dry.database == DATABASE and dry.text is not None
    assert dry.text["collation"] == created["collation"] and dry.text["collation_origin"] == "database"
    assert [m["reason"] for m in dry.missing_references] == ["table"]
    expected = DryRunTarget.from_report(dry.to_dict())

    failed = run("failed", mode="apply", on_error="undo", expected=expected)
    assert failed.failures and failed.applied > 0 and failed.undo is not None
    assert failed.undo["complete"], failed.undo
    assert {"Sentencias con error", "Objetos borrados"} <= set(target_sheets(failed.raw, tmp_path / "failed"))
    assert _tables(target, DATABASE) == set()
    if target in {"mysql", "mariadb"}:
        assert any(word in str(failed.failures[0]) for word in ("Referenced table", "Failed to open the referenced"))

    stopped = run("stopped", mode="apply", expected=expected)
    assert stopped.error is not None and _tables(target, DATABASE) == {CHILD}
    preview = undo_plan(plan, chosen, stopped.applied_positions, dry_run=True, outputs_dir=tmp_path, expected=expected)
    assert [item["name"].lower() for item in preview.undone] == [CHILD] and preview.complete
    assert "Objetos que se borrarían" in target_sheets(preview.raw, tmp_path / "preview")
    assert _tables(target, DATABASE) == {CHILD}
    _server(target, f"INSERT INTO {CHILD} VALUES (1, NULL)", DATABASE)
    kept = undo_plan(plan, chosen, stopped.applied_positions, dry_run=False, outputs_dir=tmp_path, expected=expected)
    assert kept.undone == [] and [item["reason"] for item in kept.kept if item["kind"] == "table"] == ["has_rows"]
    _server(target, f"DELETE FROM {CHILD}", DATABASE)
    undone = undo_plan(plan, chosen, stopped.applied_positions, dry_run=False, outputs_dir=tmp_path, expected=expected)
    assert undone.complete and _tables(target, DATABASE) == set()

    done = run("done", mode="apply", on_error="undo", skip_missing_references=True, expected=expected)
    assert done.error is None and len(done.skipped) == 1 and _tables(target, DATABASE) == {CHILD}
    assert PARENT in (tmp_path / "done" / "sql" / "pendientes.sql").read_text("utf-8")
    with pytest.raises(TargetChangedError):
        apply_plan(plan, (target, params), mode="apply", outputs_dir=tmp_path, expected=expected)


def test_changed_collation_invalidates_the_dry_run(tmp_path: Path) -> None:
    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")
    source, target = "postgresql", "mariadb"
    _server(target, f"DROP DATABASE IF EXISTS {DATABASE}")
    _drop(source)
    _execute(source, _ddl(source))
    try:
        _server(target, f"CREATE DATABASE {DATABASE} CHARACTER SET utf8mb4")
        plan = _child_plan(source, target, tmp_path / "plan")
        chosen = (target, {**_params(target), "database": DATABASE})
        expected = DryRunTarget.from_report(apply_plan(plan, chosen, mode="dry_run", outputs_dir=tmp_path).to_dict())
        _server(target, f"ALTER DATABASE {DATABASE} CHARACTER SET latin1")

        with pytest.raises(TargetChangedError) as info:
            apply_plan(plan, chosen, mode="apply", outputs_dir=tmp_path, expected=expected)

        assert info.value.what == "text" and _tables(target, DATABASE) == set()
    finally:
        _drop(source)
        _server(target, f"DROP DATABASE IF EXISTS {DATABASE}")


def test_oracle_undoes_in_the_schema_of_the_connection(tmp_path: Path) -> None:
    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")
    source, target = "mariadb", "oracle"
    for engine in (source, target):
        _drop(engine)
    _execute(source, _ddl(source))
    try:
        assert databases_task(target, _params(target)) == []
        plan = _child_plan(source, target, tmp_path / "plan")
        chosen = (target, _params(target))
        dry = apply_plan(plan, chosen, mode="dry_run", outputs_dir=tmp_path)
        assert len(dry.missing_references) == 1
        expected = DryRunTarget.from_report(dry.to_dict())

        failed = apply_plan(plan, chosen, mode="apply", outputs_dir=tmp_path, on_error="undo", expected=expected)

        assert failed.failures and failed.undo is not None and failed.undo["complete"], failed.undo
        assert apply_plan(plan, chosen, mode="dry_run", outputs_dir=tmp_path).conflicts == []
    finally:
        for engine in (source, target):
            _drop(engine)


@pytest.mark.parametrize("engine", ["mysql", "mariadb"])
def test_user_without_permission_is_told(engine: str) -> None:
    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")

    assert options_task(engine, _bench_params(engine))["can_create"] is not True
    rejected = create_task(engine, _bench_params(engine), f"{DATABASE}_no", None, None)
    assert rejected["rejected"] == "MIGRATE_DATABASE_NOT_ALLOWED"
    assert f"{DATABASE}_no" not in {row["name"] for row in databases_task(engine, _params(engine))}
