"""Carga bulk (Fase 9) contra los contenedores bench, **escribiendo** en el destino (fuera del CI).

Por motor: la vista previa genera el SQL **sin tocar el destino**; insert con un rechazo aislado, update y delete con
las filas afectadas contadas por PK; errores sin valores de filas.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from app.integrations.util_bbdd.bulk import BulkOptions, Target, build_bulk_preview, run_bulk
from tests.integration.test_bench_engines import PASSWORD
from tests.integration.test_bench_explorer import CHILD, PARENT, SCHEMAS, _ddl, _execute, _params

pytestmark = pytest.mark.integration

ENGINES = ("postgresql", "mysql", "mariadb", "sqlserver", "oracle")


def _drop(engine: str) -> None:
    for name in (CHILD, PARENT):
        try:
            _execute(engine, [f"DROP TABLE {name}"], ignore_errors=True)
        except Exception:  # noqa: S110 (no existe; SQL Server falla también en el COMMIT)
            pass


def _count(engine: str) -> int:
    from sqlalchemy import text
    from util_bbdd import SyncDatabaseManager

    with SyncDatabaseManager(engine, _params(engine), use_pool=False) as manager:
        with manager.get_sqlalchemy_engine().connect() as connection:
            return int(connection.execute(text(f"SELECT COUNT(*) FROM {PARENT}")).scalar_one())  # noqa: S608


@pytest.fixture(params=ENGINES)
def engine(request: pytest.FixtureRequest) -> Iterator[str]:
    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")
    name: str = request.param
    _drop(name)
    _execute(name, _ddl(name))  # PARENT (id, nombre NOT NULL) con la fila 1 'ana'
    yield name
    _drop(name)


def _run(engine: str, frame: pd.DataFrame, options: BulkOptions, tmp: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    target = Target(engine, _params(engine), SCHEMAS[engine])
    preview = build_bulk_preview(target, frame, options, outputs_dir=tmp / "out", work_dir=tmp / "work")
    before_apply = _count(engine)
    result = run_bulk(target, frame, options, expected_structure=preview["structure_hash"], outputs_dir=tmp / "apply")
    preview["count_after_preview"] = before_apply
    return preview, result


def test_insert_update_delete(engine: str, tmp_path: Path) -> None:
    inserts = pd.DataFrame({"ID": [2, 3, 4], "NOMBRE": ["eva", None, "o'brien"]})
    preview, result = _run(engine, inserts, BulkOptions(table=PARENT, operation="insert", on_error="isolate"),
                           tmp_path / "i")  # fmt: skip

    assert preview["errors"] == [] and preview["sql_file"]
    assert preview["count_after_preview"] == 1  # el modo seco no escribe
    # SQL Server va con pymssql, el driver por defecto (y el de la imagen): la vista previa lo avisa.
    assert [h["code"] for h in preview["performance_hints"]] == (["sqlserver_pymssql"] if engine == "sqlserver" else [])
    sql = (tmp_path / "i" / "out" / preview["sql_file"]).read_text(encoding="utf-8")
    assert "o''brien" in sql
    assert (result["error"], result["rejected"], result["target_rows_after"]) == (None, 1, 3), result
    assert (result["committed"], result["verified"]) == (3, None), result  # G37: la apartada cuenta como enviada

    updates = pd.DataFrame({"id": [1, 2, 99], "nombre": ["ANA", "EVA", "nadie"]})
    preview, result = _run(engine, updates, BulkOptions(table=PARENT, operation="update"), tmp_path / "u")
    assert preview["matches"] == 2 and result["error"] is None and result["matches"] == 2
    assert (result["committed"], result["verified"]) == (3, True), result

    deletes = pd.DataFrame({"id": [2, 98]})
    preview, result = _run(engine, deletes, BulkOptions(table=PARENT, operation="delete"), tmp_path / "d")
    assert preview["matches"] == 1
    assert (result["target_rows_before"], result["target_rows_after"]) == (3, 2), result
    assert (result["committed"], result["verified"]) == (2, True), result


def test_failure_message_hides_the_row_values(engine: str, tmp_path: Path) -> None:
    duplicate = pd.DataFrame({"id": [1], "nombre": ["secreto"]})
    _, result = _run(engine, duplicate, BulkOptions(table=PARENT, operation="insert"), tmp_path)

    assert result["error"] is not None, result
    assert "secreto" not in result["error"] and "[SQL" not in result["error"], result["error"]
    assert result["target_rows_after"] == 1
    assert (result["committed"], result["verified"]) == (0, None), result  # atómica y fallida: no suma


def _names(engine: str) -> dict[int, str]:
    from sqlalchemy import text
    from util_bbdd import SyncDatabaseManager

    with SyncDatabaseManager(engine, _params(engine), use_pool=False) as manager:
        with manager.get_sqlalchemy_engine().connect() as connection:
            rows = connection.execute(text(f"SELECT id, nombre FROM {PARENT} ORDER BY id")).all()  # noqa: S608
            return {int(row[0]): str(row[1]) for row in rows}


def test_numbers_into_a_text_column_are_the_same_in_every_engine(engine: str, tmp_path: Path) -> None:
    """G104 y G110: en SQL Server, un número con exponente alteraba los demás textos de su bloque."""
    values = ["01234", 1e-7, 28001.0, 28001, Decimal("1.50"), 0.5]
    frame = pd.DataFrame({"id": range(2, 8), "nombre": pd.Series(values, dtype=object)})
    preview, result = _run(engine, frame, BulkOptions(table=PARENT, operation="insert"), tmp_path)

    assert preview["errors"] == [] and result["error"] is None, result
    assert _names(engine) == {1: "ana", 2: "01234", 3: "0.0000001", 4: "28001", 5: "28001", 6: "1.50", 7: "0.5"}


def test_booleans_into_a_text_column_are_loaded_in_every_engine(engine: str, tmp_path: Path) -> None:
    """G111: en Oracle pasaban la vista previa y fallaban al cargar; si iban los primeros, alteraban a los demás."""
    frame = pd.DataFrame({"id": range(2, 6), "nombre": pd.Series([True, "01234", 7, False], dtype=object)})
    preview, result = _run(engine, frame, BulkOptions(table=PARENT, operation="insert"), tmp_path)

    assert preview["errors"] == [] and result["error"] is None, result
    names = _names(engine)
    assert (names[3], names[4]) == ("01234", "7") and names[2] != names[5], names


def test_a_decimal_key_finds_the_text_key(engine: str, tmp_path: Path) -> None:
    text_type = "VARCHAR2(20)" if engine == "oracle" else "VARCHAR(20)"
    _execute(engine, [f"DROP TABLE {CHILD}", f"DROP TABLE {PARENT}",
                      f"CREATE TABLE {PARENT} (id {text_type} PRIMARY KEY, nombre {text_type})",
                      f"INSERT INTO {PARENT} VALUES ('28001', 'ana')"])  # fmt: skip
    frame = pd.DataFrame({"id": [28001.0], "nombre": ["eva"]})
    preview, result = _run(engine, frame, BulkOptions(table=PARENT, operation="update"), tmp_path)

    assert preview["matches"] == 1 and result["error"] is None and result["matches"] == 1, result
    assert _names(engine) == {28001: "eva"}


#: Aviso de la vista previa con «Desactivar índices» (W-15.2): coste propio del motor o sin efecto (InnoDB atómico).
INDEX_HINTS = {
    "postgresql": "indexes_postgresql",
    "sqlserver": "indexes_sqlserver",
    "oracle": "indexes_oracle",
    "mysql": "indexes_no_effect",
    "mariadb": "indexes_no_effect",
}
INDEX = "ubw_it_ix_nombre"


def _index_state(engine: str) -> dict[str, str]:
    """Índices de ``PARENT`` (nombre en minúsculas → estado; en Oracle el de ``user_indexes``, en el resto «ok»)."""
    from sqlalchemy import inspect, text
    from util_bbdd import SyncDatabaseManager

    with SyncDatabaseManager(engine, _params(engine), use_pool=False) as manager:
        sa_engine = manager.get_sqlalchemy_engine()
        names = {str(i["name"]).lower() for i in inspect(sa_engine).get_indexes(PARENT, schema=SCHEMAS[engine])}
        if engine != "oracle":
            return dict.fromkeys(names, "ok")
        with sa_engine.connect() as connection:
            rows = connection.execute(text("SELECT index_name, status FROM user_indexes WHERE table_name = :t"),
                                      {"t": PARENT.upper()})  # fmt: skip
            status = {str(name).lower(): str(state) for name, state in rows}
        return {name: "ok" if status.get(name) == "VALID" else status.get(name, "?") for name in names}


@pytest.fixture
def indexed(engine: str) -> str:
    _execute(engine, [f"CREATE INDEX {INDEX} ON {PARENT} (nombre)"])
    return engine


def test_insert_with_secondary_indexes_disabled(indexed: str, tmp_path: Path) -> None:
    """W-15.2: aviso por motor, índices restaurados tal como estaban y resultado por índice."""
    engine = indexed
    before = _index_state(engine)
    assert before.get(INDEX) == "ok", before
    options = BulkOptions(table=PARENT, operation="insert", disable_indexes=True)
    frame = pd.DataFrame({"id": [2, 3, 4], "nombre": ["eva", "luis", "o'brien"]})

    preview, result = _run(engine, frame, options, tmp_path)

    hints = [h for h in preview["performance_hints"] if h["code"].startswith("indexes_")]
    assert [h["code"] for h in hints] == [INDEX_HINTS[engine]], preview["performance_hints"]
    assert (result["error"], result["target_rows_after"]) == (None, 4), result
    assert _index_state(engine) == before
    actions = {r["index"].lower(): r["action"] for r in result["index_results"]}
    if engine in ("postgresql", "sqlserver", "oracle"):
        assert actions == {INDEX: "recreated" if engine == "postgresql" else "rebuilt"}, result["index_results"]
    else:  # InnoDB en la carga atómica: util_bbdd no los toca
        assert set(actions.values()) <= {"skipped", "unsupported"}, result["index_results"]
    script = tmp_path / "apply" / "sql" / "reconstruir_indices.sql"
    assert script.exists() is (engine == "oracle")
    if engine == "oracle":
        assert INDEX.upper() in script.read_text(encoding="utf-8").upper()


def test_cancelled_insert_restores_the_indexes(indexed: str, tmp_path: Path) -> None:
    """W-15.2: cancelar entre lotes deshace la carga y deja los índices como estaban (Oracle: VALID)."""
    from app.integrations.util_bbdd.progress import RunProgress

    engine = indexed
    before = _index_state(engine)
    options = BulkOptions(table=PARENT, operation="insert", disable_indexes=True, chunk_size=100)
    chunks = [pd.DataFrame({"id": range(start, start + 200), "nombre": "x"}) for start in (10, 210, 410)]

    def frames() -> Iterator[pd.DataFrame]:
        return iter([c.copy() for c in chunks])

    target = Target(engine, _params(engine), SCHEMAS[engine])
    preview = build_bulk_preview(target, frames, options, outputs_dir=tmp_path / "out", work_dir=tmp_path / "work")
    polls = iter(range(1_000))
    progress = RunProgress(lambda message, pct: None, lambda: next(polls) >= 1, ["rows"], poll_seconds=0, total=600)
    result = run_bulk(
        target, frames, options, expected_structure=preview["structure_hash"], outputs_dir=tmp_path / "apply",
        progress=progress,
    )  # fmt: skip

    assert result["cancelled"] is True, result
    assert _count(engine) == 1
    assert _index_state(engine) == before
