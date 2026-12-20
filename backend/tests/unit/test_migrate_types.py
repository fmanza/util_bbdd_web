"""E5 (2.8.0): tipo destino elegido en el plan de migración (util_bbdd 6.0.0, GAPS G59)."""

from __future__ import annotations

import json
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest
from util_bbdd.metadata.model import ColumnMeta, PrimaryKeyMeta, TableMeta

from app.domain.runs.errors import RunParamsError
from app.domain.runs.operations import (
    MigratePlanParams,
    get_operation,
    parse_column_overrides,
    parse_type_overrides,
    validate_params,
)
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


def _mariadb_text() -> Any:
    return fake_manager(
        "mariadb",
        TableMeta("CLIENTES", None),
        ColumnMeta("CLIENTES", "ID", 1, "int(11)", "int", nullable=False),
        ColumnMeta("CLIENTES", "NOMBRE", 2, "varchar(50)", "varchar", length=50, nullable=True),
        ColumnMeta("CLIENTES", "ACTIVO", 3, "tinyint(1)", "tinyint", nullable=True),
        PrimaryKeyMeta("CLIENTES", "PK_CLIENTES", ("ID",)),
    )


def test_type_choices_carry_the_minimum_version_and_honor_target_version() -> None:
    """util_bbdd 9.1.0: versión mínima por alternativa; con ``target_version`` solo las que esa versión tiene."""
    choices = {c.source_type: c for c in migration_type_choices("mariadb", "oracle")}
    tinyint1 = choices["TINYINT(1)"]
    assert len(tinyint1.min_version) == len(tinyint1.alternatives) == len(tinyint1.value_adapters)
    assert dict(zip(tinyint1.alternatives, tinyint1.min_version, strict=True))["BOOLEAN"] == "23"

    on_19 = {c.source_type: c for c in migration_type_choices("mariadb", "oracle", "19")}
    assert on_19["TINYINT(1)"].alternatives == ("NUMBER(1,0)",)
    assert on_19["TINYINT(1)"].min_version == (None,)


@pytest.mark.parametrize(
    ("options", "expected", "absent"),
    [
        (PlannerOptions(), "VARCHAR2(50 CHAR)", None),
        (PlannerOptions(oracle_length_semantics="BYTE"), "VARCHAR2(50)", "50 CHAR"),
    ],
)
def test_oracle_length_semantics_reaches_the_planner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, options: PlannerOptions, expected: str, absent: str | None
) -> None:
    """util_bbdd 9.1.0: VARCHAR2 en caracteres por defecto; BYTE como hasta 9.0."""
    _managers(monkeypatch, mariadb=_mariadb_text())

    create_plan("mariadb", {}, schema="S", target_engine="oracle", options=options, outputs_dir=tmp_path)

    statements = "\n".join(json.loads((tmp_path / "plan" / "plan.json").read_text(encoding="utf-8"))["statements"])
    assert expected in statements
    if absent is not None:
        assert absent not in statements


def test_new_planner_options_are_passed_to_util_bbdd() -> None:
    params = MigratePlanParams.model_validate(
        {
            "source_connection": "o",
            "target_engine": "oracle",
            "target_version": "23",
            "number_fallback": "NUMERIC",
            "numeric_fallback": "NUMERIC",
            "oracle_length_semantics": "BYTE",
            "oracle_max_string_size": "32767",
        }
    )
    kwargs = _options(params).kwargs()

    assert kwargs["target_version"] == "23" and kwargs["oracle_max_string_size"] == 32767
    assert (kwargs["number_fallback"], kwargs["numeric_fallback"], kwargs["oracle_length_semantics"]) == (
        "NUMERIC",
        "NUMERIC",
        "BYTE",
    )
    from util_bbdd.migrate import MigrationPlanner

    MigrationPlanner(
        "mariadb", "oracle", **{k: v for k, v in kwargs.items() if k not in {"table_include", "table_exclude"}}
    )


@pytest.mark.parametrize("bad", ["abc", "10.", "1.2.3.4.5", "10,6"])
def test_target_version_rejected_by_the_form(bad: str) -> None:
    with pytest.raises(RunParamsError):
        validate_params(
            get_operation("migrate_plan"), {"source_connection": "o", "target_engine": "mariadb", "target_version": bad}
        )


@pytest.mark.parametrize(
    ("planner_kwargs", "key"),
    [
        ({"target_version": "10.6", "type_overrides": {"UUID": "UUID"}}, "jobs.migrate.type_override_unavailable"),
        ({"type_overrides": {"LONGTEXT": "VARCHAR2(32767 CHAR)"}}, "jobs.migrate.type_override_needs_extended"),
    ],
)
def test_version_and_extended_errors_have_their_own_message(planner_kwargs: dict[str, Any], key: str) -> None:
    from util_bbdd.migrate import MigrationPlanner

    source, target = ("postgresql", "mariadb") if "target_version" in planner_kwargs else ("mariadb", "oracle")
    with pytest.raises(ValueError) as raised:
        MigrationPlanner(source, target, **planner_kwargs)

    assert _job_error(raised.value).message.key == key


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


# --- W-B6: tipo destino por columna (util_bbdd 9.1.0, TY-13 B5) ---


def test_parse_column_overrides_keeps_the_key_and_uppercases_the_type() -> None:
    assert parse_column_overrides(" pedidos . fecha = date ; S.T.C=timestamp(6);") == {
        "pedidos.fecha": "DATE",
        "S.T.C": "TIMESTAMP(6)",
    }
    assert parse_column_overrides(None) == {}


@pytest.mark.parametrize(
    "bad", ["FECHA=DATE", "PEDIDOS.FECHA", "A.B.C.D=DATE", "PEDIDOS.FECHA=DATE; pedidos.fecha=DATE"]
)
def test_column_overrides_rejected_by_the_form(bad: str) -> None:
    with pytest.raises(RunParamsError):
        validate_params(
            get_operation("migrate_plan"),
            {"source_connection": "o", "target_engine": "mariadb", "column_overrides": bad},
        )


def test_plan_uses_the_type_chosen_for_a_column_and_proposes_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _managers(monkeypatch, oracle=_oracle_dates())
    params = MigratePlanParams.model_validate(
        {"source_connection": "o", "target_engine": "mariadb", "column_overrides": "pedidos.fecha=date"}
    )

    create_plan("oracle", {}, schema="S", target_engine="mariadb", options=_options(params), outputs_dir=tmp_path)

    viewer = json.loads((tmp_path / "plan" / "plan.json").read_text(encoding="utf-8"))
    assert viewer["column_overrides"] == {"pedidos.fecha": "DATE"}
    assert viewer["type_overrides"] == {}
    assert any("`FECHA` DATE" in s or "FECHA DATE" in s for s in viewer["statements"]), viewer["statements"]
    available = [w for w in viewer["warnings"] if w.get("code") == "TYPE_CHOICE_AVAILABLE"]
    assert [(w["table"], w["column"], w["severity"]) for w in available] == [("PEDIDOS", "FECHA", "INFO")]
    assert "DATE" in available[0]["proposals"] and len(available[0]["proposals"]) > 1


@pytest.mark.parametrize(
    ("overrides", "key"),
    [
        ({"PEDIDOS.NO_EXISTE": "DATE"}, "jobs.migrate.column_override_unknown"),
        ({"PEDIDOS.FECHA": "VARCHAR(10)"}, "jobs.migrate.column_override_invalid"),
        ({"PEDIDOS.ID": "DATE"}, None),
    ],
)
def test_column_override_errors_have_their_own_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, overrides: dict[str, str], key: str | None
) -> None:
    _managers(monkeypatch, oracle=_oracle_dates())
    options = PlannerOptions(column_overrides=tuple(overrides.items()))

    with pytest.raises(Exception) as raised:  # noqa: PT011 - la frontera de util_bbdd lanza varias clases
        create_plan("oracle", {}, schema="S", target_engine="mariadb", options=options, outputs_dir=tmp_path)

    error = _job_error(raised.value)
    assert error.code == "invalid_params"
    if key is not None:
        assert error.message.key == key
    assert "PEDIDOS." in str(error.message.params.get("key", ""))


def test_oracle_length_exceeded_reaches_the_plan_with_its_code_and_proposals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """util_bbdd 9.2.0 (W-5 de la ola 16): texto y binario que no caben en línea en Oracle llegan al plan de la web con
    ``code``, el tipo emitido y, si con ``MAX_STRING_SIZE=EXTENDED`` cabrían, la alternativa en ``proposals``."""
    _managers(
        monkeypatch,
        mariadb=fake_manager(
            "mariadb",
            TableMeta("DOCS", None),
            ColumnMeta("DOCS", "ID", 1, "int(11)", "int", nullable=False),
            ColumnMeta("DOCS", "NOTAS", 2, "varchar(5000)", "varchar", length=5000, nullable=True),
            ColumnMeta("DOCS", "HUELLA", 3, "varbinary(3000)", "varbinary", length=3000, nullable=True),
            ColumnMeta("DOCS", "IMAGEN", 4, "varbinary(40000)", "varbinary", length=40000, nullable=True),
            PrimaryKeyMeta("DOCS", "PK_DOCS", ("ID",)),
        ),
    )

    create_plan("mariadb", {}, schema="S", target_engine="oracle", options=PlannerOptions(), outputs_dir=tmp_path)

    viewer = json.loads((tmp_path / "plan" / "plan.json").read_text(encoding="utf-8"))
    exceeded = {w["column"]: w for w in viewer["warnings"] if w.get("code") == "ORACLE_LENGTH_EXCEEDED"}
    assert set(exceeded) == {"NOTAS", "HUELLA", "IMAGEN"}
    assert (exceeded["NOTAS"]["target_type"], exceeded["NOTAS"]["proposals"]) == ("CLOB", ["VARCHAR2(5000 CHAR)"])
    assert (exceeded["HUELLA"]["target_type"], exceeded["HUELLA"]["proposals"]) == ("BLOB", ["RAW(3000)"])
    assert (exceeded["IMAGEN"]["target_type"], exceeded["IMAGEN"]["proposals"]) == ("BLOB", [])
    assert all(w["severity"] == "WARNING" and w["source_type"] for w in exceeded.values())
