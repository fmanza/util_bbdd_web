"""Web 3.17.0: libros de Excel del plan de migración, de su destino y de la vista previa del volcado."""

from __future__ import annotations

import json
import logging
import zipfile
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from openpyxl import load_workbook
from util_bbdd.exceptions import OperationCancelledError
from util_bbdd.migrate.ir.results import ExecutionResult, KeptObject, UndoneObject, UndoResult

from app.integrations.util_bbdd import excel_reports
from app.integrations.util_bbdd.migrate import PlannerOptions, create_plan
from app.integrations.util_bbdd.migrate_target import TargetConflictError, apply_plan, undo_plan
from app.jobs.context import JobError
from app.jobs.operations import migrate as job
from tests.unit._migration_source import fake_manager, oracle_int_pk_and_fk

#: Lo que nunca puede salir en un libro: la contraseña de la conexión y valores de filas de un error del motor.
PASSWORD = "cl4ve-de-prueba"
ROW_VALUE = "valor-de-fila"
ENGINE_ERROR = (
    f"(1062) Duplicate entry '{ROW_VALUE}' for key 'PRIMARY'\n[SQL: INSERT INTO t VALUES ('{ROW_VALUE}')]\n"
    f"mysql://u:{PASSWORD}@10.0.0.1/ventas"
)


class DriverError(Exception):
    pass


def _plan() -> Any:
    from util_bbdd.migrate import MigrationPlanner

    return MigrationPlanner(source_engine="oracle", target_engine="mariadb").plan(oracle_int_pk_and_fk(), "S")


def _params() -> dict[str, Any]:
    return {"host": "10.0.0.1", "user": "u", "password": PASSWORD, "database": "ventas"}


@pytest.fixture
def manager(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    import util_bbdd

    source = oracle_int_pk_and_fk()
    source.get_databases.return_value = [SimpleNamespace(name="ventas", current=True)]
    monkeypatch.setattr(util_bbdd, "SyncDatabaseManager", lambda *_, **__: nullcontext(source))
    return source


@pytest.fixture
def target(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    import util_bbdd

    empty = fake_manager("mariadb")
    empty.get_databases.return_value = [SimpleNamespace(name="ventas", current=True)]
    monkeypatch.setattr(util_bbdd, "SyncDatabaseManager", lambda *_, **__: nullcontext(empty))
    return empty


def _fail_first(target: MagicMock) -> None:
    cursor = target.get_sqlalchemy_engine.return_value.raw_connection.return_value.cursor.return_value
    sent = {"count": 0}

    def execute(sql: str, *_: Any) -> None:
        if not sql.startswith("SHOW WARNINGS"):
            sent["count"] += 1
            if sent["count"] == 1:
                raise DriverError(ENGINE_ERROR)

    cursor.execute.side_effect = execute
    cursor.fetchall.return_value = [("Error", 1062, ENGINE_ERROR)]


def _sheets(path: Path) -> dict[str, list[tuple[Any, ...]]]:
    return {ws.title: list(ws.iter_rows(values_only=True)) for ws in load_workbook(path).worksheets}


def _summary(path: Path, sheet: str = "Resumen") -> dict[str, Any]:
    return {str(row[0]): row[1] for row in _sheets(path)[sheet][1:]}


def _assert_clean(path: Path) -> None:
    with zipfile.ZipFile(path) as book:
        text = "\n".join(book.read(name).decode("utf-8", "replace") for name in book.namelist())
    for secret in (PASSWORD, ROW_VALUE, "mysql://", "INSERT INTO"):
        assert secret not in text, secret


def _create(tmp_path: Path, **kwargs: Any) -> dict[str, Any]:
    return create_plan(
        "oracle", _params(), schema="S", target_engine="mariadb", options=PlannerOptions(), outputs_dir=tmp_path,
        **kwargs,
    )  # fmt: skip


# --- plan ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("locale", "warnings"), [("es", "Avisos"), ("en", "Warnings")])
def test_plan_book_matches_the_saved_plan(manager: MagicMock, tmp_path: Path, locale: Any, warnings: str) -> None:
    summary = _create(tmp_path, locale=locale)

    path = tmp_path / "excel" / "plan_migracion.xlsx"
    sheets = _sheets(path)
    plan = json.loads((tmp_path / "plan" / "plan.json").read_text(encoding="utf-8"))
    assert summary["excel"] is True and plan["excel"] is True
    assert len(sheets) == 6 and len(sheets[warnings]) - 1 == len(plan["warnings"]) > 0
    tables = [row[0] for row in list(sheets.values())[1][1:]]
    assert tables == [t["name"] for t in plan["tables"]]
    assert len(list(sheets.values())[2]) - 1 == sum(len(t["columns"]) for t in plan["tables"])
    _assert_clean(path)


def test_plan_book_failure_is_only_a_warning(
    manager: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import util_bbdd.migrate

    def broken(_plan: Any, path: Path, **_: Any) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"PK a medias")
        raise OSError(f"No space left on device: {PASSWORD}")

    monkeypatch.setattr(util_bbdd.migrate, "write_plan_excel", broken)
    with caplog.at_level(logging.WARNING):
        summary = _create(tmp_path)

    plan = json.loads((tmp_path / "plan" / "plan.json").read_text(encoding="utf-8"))
    assert summary["excel"] is False and plan["excel"] is False and plan["statements"]
    assert (tmp_path / "plan" / "migration_plan.json").is_file()
    assert (tmp_path / "sql" / "migracion_mariadb.sql").is_file()
    assert not (tmp_path / "excel" / "plan_migracion.xlsx").exists(), "no queda un libro a medias"
    assert "Excel no generado" in caplog.text and PASSWORD not in caplog.text


# --- destino ------------------------------------------------------------------------------------------------------


def test_dry_run_book_has_the_check_and_apply_has_the_result(target: MagicMock, tmp_path: Path) -> None:
    dry = apply_plan(_plan(), ("mariadb", _params()), mode="dry_run", outputs_dir=tmp_path)
    assert excel_reports.write_target_report(dry.raw, tmp_path / "dry", "es") is True
    checked = _sheets(tmp_path / "dry" / "excel" / "resultado_migracion.xlsx")
    assert list(checked) == [
        "Resumen", "Conflictos", "Objetos rechazados", "Vistas", "Claves que no encajan", "Claves largas",
    ]  # fmt: skip

    _fail_first(target)
    report = apply_plan(_plan(), ("mariadb", _params()), mode="apply", outputs_dir=tmp_path, on_error="continue")
    assert excel_reports.write_target_report(report.raw, tmp_path, "es") is True
    path = tmp_path / "excel" / "resultado_migracion.xlsx"
    applied = _sheets(path)
    assert list(applied) == ["Resumen", "Sentencias con error", "Claves omitidas"]
    assert [row[0] for row in applied["Sentencias con error"][1:]] == [f["position"] for f in report.failures]
    assert report.applied in _summary(path).values()
    _assert_clean(path)


def test_undo_book_and_nothing_to_tell(target: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    plan = _plan()
    kept = KeptObject("table", "PEDIDOS", "error", ENGINE_ERROR)
    result = UndoResult("ventas", (UndoneObject("table", "CLIENTES", "DROP TABLE x"),), (kept,), False)
    monkeypatch.setattr(type(plan), "undo", MagicMock(side_effect=[result, RuntimeError(ENGINE_ERROR)]))

    done = undo_plan(plan, ("mariadb", _params()), [1], dry_run=False, outputs_dir=tmp_path)
    assert excel_reports.write_target_report(done.raw, tmp_path, "en") is True
    path = tmp_path / "excel" / "resultado_migracion.xlsx"
    names = list(_sheets(path))
    assert len(names) == 3 and "Resumen" not in names
    _assert_clean(path)

    broken = undo_plan(plan, ("mariadb", _params()), [1], dry_run=False, outputs_dir=tmp_path)
    assert broken.error is not None
    assert excel_reports.write_target_report(broken.raw, tmp_path / "otro", "en") is None
    assert not (tmp_path / "otro").exists()


def _run_job(monkeypatch: pytest.MonkeyPatch, run_dir: Path, plan: Any, locale: str = "es", **params: Any) -> Any:
    """``run_apply`` con el destino ya comprobado; devuelve su contexto."""
    statements = SimpleNamespace(plan={"statements": ["x"], "statements_hash": "h"}, stored={}, previous={})
    target = job._Target(statements.plan, {}, "destino", None, "huella", {}, locale)  # type: ignore[arg-type]
    monkeypatch.setattr(job, "_recheck", lambda *_: target)
    monkeypatch.setattr(job, "restore_plan", lambda *_: plan)
    return SimpleNamespace(
        run_dir=run_dir, params={"plan_run": "0" * 26, "target_connection": "destino", "mode": "apply", **params},
        connection_params=lambda *_: ("mariadb", _params()), progress=lambda *_: None,
        cancel_requested=lambda: False, logger=logging.getLogger("prueba"),
    )  # fmt: skip


def _report(run_dir: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((run_dir / job.REPORT_PATH).read_text(encoding="utf-8"))
    return data


def test_failed_apply_keeps_its_report_and_its_book(
    target: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fail_first(target)
    ctx = _run_job(monkeypatch, tmp_path, _plan(), locale="en", on_error="continue")

    with pytest.raises(JobError) as error:
        job.run_apply(ctx)

    report = _report(tmp_path)
    assert error.value.code == "apply_partial"
    assert report["excel"] is True and report["target_fingerprint"] == "huella" and "raw" not in report
    assert "Summary" in _sheets(tmp_path / "outputs/excel/resultado_migracion.xlsx")


def test_a_broken_book_changes_nothing_else(target: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import util_bbdd.migrate

    seen: list[bool] = []

    def broken(path: Path, **_: Any) -> None:
        seen.append((tmp_path / job.REPORT_PATH).is_file())
        raise PermissionError("abierto en Excel")

    monkeypatch.setattr(util_bbdd.migrate, "write_target_excel", broken)

    job.run_apply(_run_job(monkeypatch, tmp_path, _plan()))

    report = _report(tmp_path)
    assert seen == [True], "el informe se escribe antes que el libro"
    assert report["excel"] is False and report["applied"] == report["statements"] > 0 and report["error"] is None


def test_conflicts_found_when_applying_are_in_the_book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import util_bbdd
    from util_bbdd.metadata.model import TableMeta

    busy = fake_manager("mariadb", TableMeta("CLIENTES", None))
    monkeypatch.setattr(util_bbdd, "SyncDatabaseManager", lambda *_, **__: nullcontext(busy))
    with pytest.raises(TargetConflictError):
        apply_plan(_plan(), ("mariadb", _params()), mode="apply", outputs_dir=tmp_path)

    with pytest.raises(JobError) as error:
        job.run_apply(_run_job(monkeypatch, tmp_path, _plan()))

    assert error.value.code == "target_conflict" and _report(tmp_path)["excel"] is True
    conflicts = _sheets(tmp_path / "outputs/excel/resultado_migracion.xlsx")["Conflictos"]
    assert [str(row[0]).upper() for row in conflicts[1:]] == ["CLIENTES"]


def test_cancelled_apply_has_what_was_applied(
    target: MagicMock, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = _plan()
    cancelled = OperationCancelledError("parada")
    cancelled.result = ExecutionResult(("a", "b"), applied=1, applied_positions=(1,))
    monkeypatch.setattr(type(plan), "execute", MagicMock(side_effect=[ExecutionResult(("a", "b")), cancelled]))

    with pytest.raises(JobError) as error:
        job.run_apply(_run_job(monkeypatch, tmp_path, plan))

    assert error.value.code == "cancelled" and _report(tmp_path)["applied_positions"] == [1]
    assert 1 in _summary(tmp_path / "outputs/excel/resultado_migracion.xlsx").values()
