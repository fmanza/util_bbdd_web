"""Web 3.15.0: qué hacer si falla una sentencia, claves a tablas que faltan, borrar lo creado y destino comprobado."""

from __future__ import annotations

import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from util_bbdd.exceptions import OperationCancelledError
from util_bbdd.migrate.ir.results import KeptObject, UndoneObject, UndoResult

from app.integrations.util_bbdd.migrate import PlannerOptions
from app.integrations.util_bbdd.migrate_target import (
    ApplyReport,
    DryRunTarget,
    TargetChangedError,
    applied_positions,
    apply_plan,
    undo_plan,
)
from app.jobs.context import JobError
from app.jobs.operations.migrate import _raise_for_report
from tests.unit._migration_source import fake_manager, oracle_int_pk_and_fk


class DriverError(Exception):
    pass


def _plan(target: str = "mariadb") -> Any:
    from util_bbdd.migrate import MigrationPlanner

    return MigrationPlanner(source_engine="oracle", target_engine=target).plan(oracle_int_pk_and_fk(), "S")


@pytest.fixture
def target(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    import util_bbdd

    manager = fake_manager("mariadb")
    manager.get_databases.return_value = [SimpleNamespace(name="ventas", current=True)]
    monkeypatch.setattr(util_bbdd, "SyncDatabaseManager", lambda *_, **__: nullcontext(manager))
    return manager


def _fail(target: MagicMock, *positions: int) -> None:
    """La sentencia enviada en cada posición falla; ``SHOW WARNINGS`` da la causa."""
    cursor = target.get_sqlalchemy_engine.return_value.raw_connection.return_value.cursor.return_value
    sent = {"count": 0}

    def execute(sql: str, *_: Any) -> None:
        if sql.startswith("SHOW WARNINGS"):
            return
        sent["count"] += 1
        if sent["count"] in positions:
            raise DriverError("(1005) Can't create table (errno: 150)")

    cursor.execute.side_effect = execute
    cursor.fetchall.return_value = [("Warning", 150, "Referenced table 'x' not found")]


def _error(report: ApplyReport) -> JobError:
    with pytest.raises(JobError) as info:
        _raise_for_report(report)
    for lang in ("es", "en"):
        assert "{" not in info.value.message.render(lang)
    return info.value


def test_continue_applies_the_rest_and_reports_the_cause(target: MagicMock, tmp_path: Path) -> None:
    _fail(target, 1)

    report = apply_plan(_plan(), ("mariadb", {}), mode="apply", outputs_dir=tmp_path, on_error="continue")

    assert 1 not in report.applied_positions and report.applied == len(report.applied_positions)
    assert report.applied == report.statements - 1
    assert report.failures[0]["detail"] == "Referenced table 'x' not found"
    assert report.failures[0]["statement"].startswith("CREATE TABLE"), "la sentencia real, no su comentario"
    assert report.failed_statement == report.failures[0]["statement"].splitlines()[0]
    assert report.undo is None and report.database == "ventas"
    error = _error(report)
    assert error.code == "apply_partial" and f"1 de {report.statements}" in error.message.render("es")


def test_undo_only_runs_after_a_failure_and_with_what_was_applied(
    target: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[list[int], bool]] = []
    result = UndoResult("ventas", (UndoneObject("table", "CLIENTES", "DROP TABLE x"),), (), False)

    def undo(_self: Any, _target: Any, positions: Any, *, dry_run: bool, **_: Any) -> UndoResult:
        calls.append((list(positions), dry_run))
        return result

    plan = _plan()
    monkeypatch.setattr(type(plan), "undo", undo)

    fine = apply_plan(plan, ("mariadb", {}), mode="apply", outputs_dir=tmp_path, on_error="undo")
    assert fine.undo is None and calls == [], "sin fallos no se borra nada"
    _raise_for_report(fine)

    _fail(target, 2)
    report = apply_plan(plan, ("mariadb", {}), mode="apply", outputs_dir=tmp_path, on_error="undo")

    assert calls == [(report.applied_positions, False)] and 2 not in report.applied_positions
    assert report.undo is not None and report.undo["complete"]
    assert report.undo["undone"] == [{"kind": "table", "name": "CLIENTES"}]
    error = _error(report)
    assert error.code == "apply_undone" and "se borró todo lo creado" in error.message.render("es")


def test_undo_that_keeps_objects_fails_or_is_cancelled_says_so(
    target: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _plan()
    kept = UndoResult("ventas", (), (KeptObject("table", "CLIENTES", "has_rows", "tiene filas"),), False)
    cancelled = OperationCancelledError("parada")
    cancelled.result = kept
    keys = []
    for outcome in (kept, cancelled, RuntimeError("(2013) Lost connection\nmysql://u:secreto@h/d")):
        monkeypatch.setattr(type(plan), "undo", MagicMock(side_effect=[outcome]))
        _fail(target, 2)
        report = apply_plan(plan, ("mariadb", {}), mode="apply", outputs_dir=tmp_path, on_error="undo")
        assert report.applied > 0, "el informe de lo aplicado no se pierde"
        assert "secreto" not in json.dumps(report.to_dict())
        keys.append(_error(report).message.key)

    assert keys == [
        "jobs.migrate.apply_undone_partly", "jobs.migrate.apply_undo_cancelled", "jobs.migrate.apply_undo_failed",
    ]  # fmt: skip


def test_cancelling_does_not_undo(target: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.integrations.util_bbdd.progress import RunProgress

    plan = _plan()
    monkeypatch.setattr(type(plan), "undo", MagicMock(side_effect=AssertionError("no debe llamarse")))
    _fail(target, 1)
    polls = iter([False, False, True])
    progress = RunProgress(lambda *_: None, lambda: next(polls, True), ["statements", "undo"], poll_seconds=0)

    report = apply_plan(plan, ("mariadb", {}), mode="apply", outputs_dir=tmp_path, on_error="undo", progress=progress)

    assert report.cancelled and report.undo is None
    assert report.applied_positions == [2], "la primera falló: se enviaron dos y se aplicó una"
    assert _error(report).code == "cancelled"


def _external_plan() -> Any:
    """Plan con una clave hacia una tabla de otro schema, que no crea."""
    from util_bbdd.metadata.model import ColumnMeta, ForeignKeyMeta, PrimaryKeyMeta, TableMeta
    from util_bbdd.migrate import MigrationPlanner

    source = fake_manager(
        "oracle",
        TableMeta("PEDIDOS", None),
        ColumnMeta("PEDIDOS", "ID", 1, "NUMBER(10)", "NUMBER", precision=10, scale=0, nullable=False),
        PrimaryKeyMeta("PEDIDOS", "PK_PEDIDOS", ("ID",)),
        ForeignKeyMeta("PEDIDOS", "FK_EMP", ("ID",), "RH", "EMPLEADOS", ("ID",), "NO ACTION", "NO ACTION"),
    )
    return MigrationPlanner(source_engine="oracle", target_engine="mariadb").plan(source, "S")


def test_missing_references_are_named_and_can_be_skipped(target: MagicMock, tmp_path: Path) -> None:
    plan = _external_plan()

    dry = apply_plan(plan, ("mariadb", {}), mode="dry_run", outputs_dir=tmp_path)
    _raise_for_report(dry)  # no impide aplicar: se elige al aplicar
    applied = apply_plan(plan, ("mariadb", {}), mode="apply", outputs_dir=tmp_path, skip_missing_references=True)

    (missing,) = dry.missing_references
    assert (missing["ref_schema"], missing["ref_table"].upper(), missing["reason"]) == ("RH", "EMPLEADOS", "table")
    assert applied.error is None and applied.applied == applied.statements - 1
    assert applied.skipped[0]["reference"]["table"].upper() == "PEDIDOS"
    pending = (tmp_path / "sql" / "pendientes.sql").read_text(encoding="utf-8")
    assert "FOREIGN KEY" in pending.upper() and "EMPLEADOS" in pending.upper()


@pytest.mark.parametrize(
    ("expected", "what"),
    [
        (DryRunTarget(database="otra"), "database"),
        (DryRunTarget(schema="otro"), "database"),
        (DryRunTarget(database="ventas", charset="latin1"), "text"),
        (DryRunTarget(database="ventas", collation="latin1_spanish_ci"), "text"),
    ],
)
def test_apply_and_undo_refuse_a_target_that_changed(
    target: MagicMock, tmp_path: Path, expected: DryRunTarget, what: str
) -> None:
    from util_bbdd.metadata.model import DatabaseMeta, Kind

    target.metadata_source.data[Kind.DATABASE] = [DatabaseMeta("11.4", "utf8mb4", "utf8mb4_unicode_ci")]
    plan = _plan()

    with pytest.raises(TargetChangedError) as applying:
        apply_plan(plan, ("mariadb", {}), mode="apply", outputs_dir=tmp_path, expected=expected)
    with pytest.raises(TargetChangedError):
        undo_plan(plan, ("mariadb", {}), [1], dry_run=False, outputs_dir=tmp_path, expected=expected)

    assert applying.value.what == what
    target.get_sqlalchemy_engine.assert_not_called()
    same = DryRunTarget("ventas", "", "utf8mb4", "utf8mb4_unicode_ci")
    assert apply_plan(plan, ("mariadb", {}), mode="apply", outputs_dir=tmp_path, expected=same).error is None


def _dry(**changes: Any) -> ApplyReport:
    return ApplyReport(mode="dry_run", statements_hash="h", statements=2, **changes)


def test_dry_run_fails_with_an_unknown_collation_or_a_key_that_does_not_fit() -> None:
    text = {"charset": "utf8mb4", "collation": "utf8mb4_polish_ci", "exists": False}
    key = {"table": "t", "key": "PRIMARY", "columns": ["a"], "size": 4000, "limit": 3072, "effect": "rejected"}

    missing, long_key = _error(_dry(text=text)), _error(_dry(long_keys=[key]))

    assert missing.code == "collation_missing" and "utf8mb4 / utf8mb4_polish_ci" in missing.message.render("es")
    assert long_key.code == "key_too_long" and "t.PRIMARY (4000)" in long_key.message.render("es")
    _raise_for_report(_dry(text={**text, "exists": None}, long_keys=[{**key, "effect": "truncated"}]))


def test_applied_positions_of_new_old_and_interrupted_runs(tmp_path: Path) -> None:
    audit = tmp_path / "migracion.jsonl"
    events = [("ok", 1), ("failed", 2), ("skipped", 3), ("ok", 4)]
    lines = [json.dumps({"kind": "statement", "status": s, "attributes": {"position": p}}) for s, p in events]
    audit.write_text("\n".join([json.dumps({"kind": "plan_warning", "status": "ok"}), *lines, '{"ki']), "utf-8")

    assert applied_positions({"applied": 2, "applied_positions": [1, 4]}, audit) == [1, 4]
    assert applied_positions({"applied": 3}, audit) == [1, 2, 3], "antes de la 3.15.0 paraban en el primer fallo"
    assert applied_positions(None, audit) == [1, 4]
    assert applied_positions(None, tmp_path / "no-esta.jsonl") == []


def test_empty_charset_leaves_it_to_the_database() -> None:
    """Antes de la 3.15.0 vacío era ``utf8mb4`` en MariaDB y MySQL."""
    from util_bbdd.migrate import MigrationPlanner

    def ddl(target: str, **options: Any) -> str:
        kwargs = PlannerOptions(**options).kwargs()
        plan = MigrationPlanner(source_engine="oracle", target_engine=target, **kwargs)
        return str(plan.plan(_text_source(), "S").emit_ddl()).upper()

    assert "CHARSET" not in ddl("mariadb") and "COLLATE" not in ddl("mariadb")
    assert "LATIN1" in ddl("mariadb", charset="latin1")
    assert "COLLATE" not in ddl("postgresql")
    assert 'COLLATE "ES_ES.UTF8"' in ddl("postgresql", pg_collation="es_ES.utf8")


def _text_source() -> MagicMock:
    from util_bbdd.metadata.model import ColumnMeta, TableMeta

    column = ColumnMeta("T", "A", 1, "VARCHAR2(20)", "VARCHAR2", length=20, nullable=True)
    return fake_manager("oracle", TableMeta("T", None), column)


def test_engine_messages_do_not_show_row_values() -> None:
    """El informe de una migración lo ven todos los miembros del proyecto."""
    from app.integrations.util_bbdd.migrate_target import _message

    text = _message("Duplicate entry '12345678Z' for key 'clientes.uq_nif'")

    assert text is not None and "12345678Z" not in text and "Duplicate entry" in text
