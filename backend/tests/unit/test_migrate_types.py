"""E5 (2.8.0): tipo destino elegido en el plan de migración (util_bbdd 6.0.0, GAPS G59)."""

from __future__ import annotations

import json
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest
from util_bbdd.metadata.model import ColumnMeta, PrimaryKeyMeta, TableMeta

from app.domain.runs.errors import RunParamsError
from app.domain.runs.operations import MigratePlanParams, get_operation, parse_type_overrides, validate_params
from app.integrations.util_bbdd.catalog import UnknownEngineError, migration_type_choices
from app.integrations.util_bbdd.migrate import PlannerOptions, create_plan
from app.jobs.operations.migrate import _job_error, _options
from tests.unit._migration_source import fake_manager


def _managers(monkeypatch: pytest.MonkeyPatch, **by_engine: Any) -> None:
    import util_bbdd

    monkeypatch.setattr(util_bbdd, "SyncDatabaseManager", lambda db_type, *_, **__: nullcontext(by_engine[db_type]))


def _oracle_dates() -> Any:
    return fake_manager(
        "oracle",
        TableMeta("PEDIDOS", None),
        ColumnMeta("PEDIDOS", "ID", 1, "NUMBER(10)", "NUMBER", precision=10, scale=0, nullable=False),
        ColumnMeta("PEDIDOS", "FECHA", 2, "DATE", "DATE", nullable=True),
        PrimaryKeyMeta("PEDIDOS", "PK_PEDIDOS", ("ID",)),
    )


def test_parse_type_overrides_normalizes() -> None:
    assert parse_type_overrides(" datetime = timestamp ;TIME=interval  day to second;") == {
        "DATETIME": "TIMESTAMP",
        "TIME": "INTERVAL DAY TO SECOND",
    }
    assert parse_type_overrides(None) == {}


@pytest.mark.parametrize("bad", ["DATETIME", "=DATE", "DATE=DATE; DATE=DATETIME", "DATE=DROP TABLE x;--"])
def test_type_overrides_rejected_by_the_form(bad: str) -> None:
    with pytest.raises(RunParamsError):
        validate_params(
            get_operation("migrate_plan"), {"source_connection": "o", "target_engine": "mariadb", "type_overrides": bad}
        )


def test_type_overrides_are_normalized_in_the_params() -> None:
    params = validate_params(
        get_operation("migrate_plan"),
        {"source_connection": "o", "target_engine": "mariadb", "type_overrides": "date=date"},
    )

    assert params["type_overrides"] == "DATE=DATE"


def test_type_choices_come_from_util_bbdd() -> None:
    choices = {c.source_type: c for c in migration_type_choices("mariadb", "oracle")}

    assert choices["DATETIME"].default == "DATE"
    assert "TIMESTAMP" in choices["DATETIME"].alternatives
    assert migration_type_choices("mysql", "mariadb") == ()
    with pytest.raises(UnknownEngineError):
        migration_type_choices("oracle", "oracle")


def test_plan_uses_the_chosen_type_and_records_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _managers(monkeypatch, oracle=_oracle_dates())
    params = MigratePlanParams.model_validate(
        {"source_connection": "o", "target_engine": "mariadb", "type_overrides": "DATE=DATE"}
    )

    create_plan("oracle", {}, schema="S", target_engine="mariadb", options=_options(params), outputs_dir=tmp_path)

    viewer = json.loads((tmp_path / "plan" / "plan.json").read_text(encoding="utf-8"))
    assert viewer["type_overrides"] == {"DATE": "DATE"}
    assert any("`FECHA` DATE" in s or "FECHA DATE" in s for s in viewer["statements"]), viewer["statements"]
    assert any(w.get("code") == "TYPE_OVERRIDDEN" for w in viewer["warnings"])


def test_plan_without_overrides_keeps_the_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _managers(monkeypatch, oracle=_oracle_dates())

    create_plan("oracle", {}, schema="S", target_engine="mariadb", options=PlannerOptions(), outputs_dir=tmp_path)

    viewer = json.loads((tmp_path / "plan" / "plan.json").read_text(encoding="utf-8"))
    assert viewer["type_overrides"] == {}
    assert any("DATETIME" in s for s in viewer["statements"])


def test_invalid_alternative_is_a_params_error_with_its_own_message() -> None:
    from util_bbdd.migrate import MigrationPlanner

    with pytest.raises(ValueError) as raised:
        MigrationPlanner("oracle", "mariadb", type_overrides={"DATE": "VARCHAR(10)"})

    error = _job_error(raised.value)
    assert error.code == "invalid_params"
    assert error.message.key == "jobs.migrate.type_override_invalid"
    assert error.message.params["target_type"] == "VARCHAR(10)"


@pytest.mark.parametrize(("source", "target"), [("oracle", "oracle"), ("oracle", "nope"), ("nope", "mariadb")])
def test_unsupported_engines_are_recognized_by_code(source: str, target: str) -> None:
    from util_bbdd.migrate import MigrationPlanner

    with pytest.raises(ValueError) as raised:
        MigrationPlanner(source, target)

    assert _job_error(raised.value).message.key == "jobs.migrate.engines_unsupported"


def test_no_matching_tables_is_recognized_by_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _managers(monkeypatch, oracle=_oracle_dates())
    options = PlannerOptions(table_include="NADA_*")

    with pytest.raises(ValueError) as raised:
        create_plan("oracle", {}, schema="S", target_engine="mariadb", options=options, outputs_dir=tmp_path)

    assert _job_error(raised.value).message.key == "jobs.migrate.no_matching_tables"
