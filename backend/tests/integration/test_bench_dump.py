"""Volcado de datos (Fase 8) contra los contenedores bench, **escribiendo** en el destino (fuera del CI).

Origen y destino con ``ubw_it_cliente``/``ubw_it_pedido`` (FK); la vista previa coincide con el orden de util_bbdd,
el volcado vacía y copia, las constraints se reactivan y, añadiendo sobre una PK repetida, el rechazo se aísla.
Las constraints que deja desactivadas un proceso muerto (con su diario) se restauran (G31).
"""

from __future__ import annotations

import time
from decimal import Decimal
from pathlib import Path

import pytest

from app.integrations.util_bbdd.dump import DumpOptions, Endpoint, build_preview, restore_constraints, run_dump
from app.integrations.util_bbdd.excel_reports import DUMP_PREVIEW_REPORT
from tests.integration.test_bench_engines import PASSWORD
from tests.integration.test_bench_explorer import CHILD, PARENT, SCHEMAS, _ddl, _execute, _ident, _params
from tests.integration.test_bench_migrate import book_sheets

pytestmark = pytest.mark.integration

PAIRS = [
    ("postgresql", "mysql"),
    ("mysql", "postgresql"),
    ("oracle", "sqlserver"),
    ("mariadb", "oracle"),
    ("postgresql", "mariadb"),
]
NAMES = [CHILD, CHILD.upper(), PARENT, PARENT.upper()]


def _drop(engine: str) -> None:
    for name in NAMES:
        try:
            _execute(engine, [f"DROP TABLE {name}"], ignore_errors=True)
        except Exception:  # noqa: S110 (no existe; SQL Server falla también en el COMMIT)
            pass


def _count(engine: str, table: str) -> int:
    from sqlalchemy import text
    from util_bbdd import SyncDatabaseManager

    with SyncDatabaseManager(engine, _params(engine), use_pool=False) as manager:
        with manager.get_sqlalchemy_engine().connect() as connection:
            return int(connection.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one())  # noqa: S608


@pytest.fixture(params=PAIRS, ids=lambda p: f"{p[0]}-{p[1]}")
def pair(request: pytest.FixtureRequest) -> tuple[str, str]:
    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")
    source, target = request.param
    for engine in (source, target):
        _drop(engine)
    _execute(source, [*_ddl(source), f"INSERT INTO {CHILD} VALUES (10, 1)", f"INSERT INTO {CHILD} VALUES (11, 1)"])
    # Destino con las mismas tablas y una fila previa en el padre (``_ddl`` inserta id=1).
    _execute(target, _ddl(target))
    yield source, target
    for engine in (source, target):
        _drop(engine)


def _endpoints(source: str, target: str) -> tuple[Endpoint, Endpoint]:
    return Endpoint(source, _params(source), SCHEMAS[source]), Endpoint(target, _params(target), SCHEMAS[target])


def test_preview_and_full_dump(pair: tuple[str, str], tmp_path: Path) -> None:
    source, target = _endpoints(*pair)
    options = DumpOptions(tables=(PARENT, CHILD), truncate_target=True)

    preview = build_preview(source, target, options, outputs_dir=tmp_path / "preview")
    result = run_dump(source, target, options=options, expected_structure=preview["structure_hash"],
                      outputs_dir=tmp_path / "out", work_dir=tmp_path / "work")  # fmt: skip

    assert preview["excel"] is True
    assert "Orden de carga" in book_sheets(tmp_path / "preview" / "excel" / DUMP_PREVIEW_REPORT)
    assert [t.lower() for t in preview["load_order"]] == [PARENT, CHILD]
    assert result["load_order"] == preview["load_order"]
    assert {t["status"] for t in result["tables"]} == {"success"}, result["tables"]
    assert _count(pair[1], PARENT) == 1 and _count(pair[1], CHILD) == 2
    assert all(c["status"] in {"enabled", "unverified"} for c in result["constraints"]), result["constraints"]
    assert (tmp_path / "out" / "excel" / "volcado.xlsx").exists()


def _wait_until_readable(engine: str) -> None:
    """Oracle: una transacción de solo lectura no lee una tabla recién creada (ORA-01466) hasta segundos después."""
    from sqlalchemy.exc import DatabaseError
    from util_bbdd import SyncDatabaseManager

    if engine != "oracle":
        return
    with SyncDatabaseManager(engine, _params(engine), use_pool=False) as manager:
        for _ in range(40):
            with manager.get_sqlalchemy_engine().connect() as connection:
                connection.exec_driver_sql("SET TRANSACTION READ ONLY")
                try:
                    for table in (PARENT, CHILD):
                        connection.exec_driver_sql(f"SELECT COUNT(*) FROM {table}")  # noqa: S608
                    return
                except DatabaseError as exc:
                    if "ORA-01466" not in str(exc):
                        raise
            time.sleep(0.5)
    raise AssertionError("las tablas recién creadas no se dejaron leer en 20 s")


def test_consistent_read_in_each_engine(pair: tuple[str, str], tmp_path: Path) -> None:
    """util_bbdd 9.10.0: PostgreSQL comparte la foto entre conexiones; los demás leen por una sola."""
    source, target = _endpoints(*pair)
    options = DumpOptions(
        tables=(PARENT, CHILD), truncate_target=True, read_consistency="snapshot", max_parallel_tables=2
    )
    _wait_until_readable(pair[0])

    preview = build_preview(source, target, options)
    result = run_dump(source, target, options=options, expected_structure=preview["structure_hash"],
                      outputs_dir=tmp_path / "out", work_dir=tmp_path / "work", reviewed=preview)  # fmt: skip

    shared = pair[0] == "postgresql"
    assert result["consistent_read"] == ("shared" if shared else "single")
    assert ("CONSISTENT_READ_SERIALIZED" in {w["code"] for w in preview["warnings"]}) is not shared
    assert {t["status"] for t in result["tables"]} == {"success"}, result["tables"]
    assert _count(pair[1], PARENT) == 1 and _count(pair[1], CHILD) == 2


def test_consistent_read_from_sqlserver_depends_on_its_database(tmp_path: Path) -> None:
    """Sin ``ALLOW_SNAPSHOT_ISOLATION`` en la base falla con su texto y sin escribir; con ella, vuelca."""
    from sqlalchemy import text
    from util_bbdd import SyncDatabaseManager

    from app.jobs.operations.dump import _job_error

    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")
    pair = ("sqlserver", "postgresql")
    for engine in pair:
        _drop(engine)
        _execute(engine, _ddl(engine))
    try:
        with SyncDatabaseManager("sqlserver", _params("sqlserver"), use_pool=False) as manager:
            with manager.get_sqlalchemy_engine().connect() as connection:
                query = "SELECT snapshot_isolation_state FROM sys.databases WHERE database_id = DB_ID()"
                enabled = connection.execute(text(query)).scalar_one() == 1
        source, target = _endpoints(*pair)
        options = DumpOptions(tables=(PARENT,), truncate_target=True, read_consistency="snapshot")
        if not enabled:
            with pytest.raises(Exception) as info:  # noqa: PT011 (DumpError de util_bbdd, se comprueba su traducción)
                build_preview(source, target, options)
            assert _job_error(info.value).message.key == "jobs.dump.consistent_read.snapshot_isolation_off"
            return
        preview = build_preview(source, target, options)
        result = run_dump(source, target, options=options, expected_structure=preview["structure_hash"],
                          outputs_dir=tmp_path / "out", work_dir=tmp_path / "work", reviewed=preview)  # fmt: skip
        assert (result["consistent_read"], result["tables"][0]["status"]) == ("single", "success")
    finally:
        for engine in pair:
            _drop(engine)


DECIMALS = ["12345678901234567890.5", "0.12345678901234567891", "3"]


@pytest.mark.parametrize(
    ("source", "number", "target", "stored_as", "values"),
    [
        ("postgresql", "NUMERIC", "sqlserver", "NVARCHAR(60)", DECIMALS),
        ("mysql", "DECIMAL(40,20)", "sqlserver", "NVARCHAR(60)", DECIMALS),
        ("oracle", "NUMBER", "sqlserver", "NVARCHAR(60)", DECIMALS),
        ("postgresql", "DOUBLE PRECISION", "sqlserver", "NVARCHAR(60)", ["1234567.891", "0.0000000001", "3"]),
        ("oracle", "NUMBER", "mariadb", "VARCHAR(60)", ["100000000000000000000", "5"]),
        ("oracle", "NUMBER", "mariadb", "DECIMAL(40,2)", ["-100000000000000000000", "0.5"]),
        ("mysql", "DOUBLE", "postgresql", "INTEGER", ["3", "5"]),
        ("postgresql", "DOUBLE PRECISION", "oracle", "VARCHAR2(400)", ["1.5e300", "1.5e-200", "3"]),
    ],
)
def test_numbers_keep_their_value(
    source: str, number: str, target: str, stored_as: str, values: list[str], tmp_path: Path
) -> None:
    """Se guardaban con otro valor, sin error; los dos últimos casos (util_bbdd 11.2.6 y 11.2.7) no se cargaban.

    Decimales hacia texto de SQL Server (util_bbdd 11.2.4), ``FLOAT`` hacia texto de SQL Server (seis cifras) y enteros
    de más de 64 bits hacia MariaDB (``18446744073709551615``), estos dos antes de util_bbdd 11.2.5.
    """
    from sqlalchemy import text
    from util_bbdd import SyncDatabaseManager

    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")
    table = "ubw_it_decimal"
    drop = [f"DROP TABLE {table}"]
    for engine in (source, target):
        try:
            _execute(engine, drop, ignore_errors=True)
        except Exception:  # noqa: S110 (no existe; SQL Server falla también en el COMMIT)
            pass
    try:
        rows = [f"INSERT INTO {table} VALUES ({i}, {value})" for i, value in enumerate(values)]  # noqa: S608
        _execute(source, [f"CREATE TABLE {table} (id INT PRIMARY KEY, v {number})", *rows])
        _execute(target, [f"CREATE TABLE {table} (id INT PRIMARY KEY, v {stored_as})"])
        origin, destination = _endpoints(source, target)
        options = DumpOptions(tables=(table,), truncate_target=True)

        preview = build_preview(origin, destination, options)
        result = run_dump(origin, destination, options=options, expected_structure=preview["structure_hash"],
                          outputs_dir=tmp_path / "out", work_dir=tmp_path / "work")  # fmt: skip

        assert [t["status"] for t in result["tables"]] == ["success"], result["tables"]
        with SyncDatabaseManager(target, _params(target), use_pool=False) as manager:
            with manager.get_sqlalchemy_engine().connect() as connection:
                stored = connection.execute(text(f"SELECT v FROM {table} ORDER BY id")).scalars().all()  # noqa: S608
        # MySQL declara 20 decimales y los entrega todos.
        expected = [f"{Decimal(v):.20f}" for v in values] if source == "mysql" else values
        if values is DECIMALS:  # la forma del texto de un FLOAT depende del driver: de los demás se compara el valor
            assert list(stored) == expected
        assert [Decimal(v) for v in stored] == [Decimal(v) for v in values]
    finally:
        for engine in (source, target):
            _execute(engine, drop, ignore_errors=True)


def test_append_isolates_the_duplicated_key(pair: tuple[str, str], tmp_path: Path) -> None:
    source, target = _endpoints(*pair)
    options = DumpOptions(tables=(PARENT,), truncate_target=False, on_error="isolate")

    preview = build_preview(source, target, options)
    result = run_dump(source, target, options=options, expected_structure=preview["structure_hash"],
                      outputs_dir=tmp_path / "out", work_dir=tmp_path / "work")  # fmt: skip

    table = result["tables"][0]
    # G32 resuelto en util_bbdd 4.4.0: también con destino Oracle se aparta la PK duplicada (ORA-00001).
    assert (table["status"], table["rows_rejected"]) == ("success", 1), table["error"]
    assert (tmp_path / "out" / "rejects" / "rechazos.csv").exists()
    assert _count(pair[1], PARENT) == 1


def test_duplicate_key_error_hides_the_value(pair: tuple[str, str], tmp_path: Path) -> None:
    """G34: MySQL/MariaDB y SQL Server ponen el valor de la clave en la primera línea; se enmascara."""
    if pair[1] not in {"mysql", "mariadb", "sqlserver"}:
        pytest.skip("Solo destinos que incluyen el valor de la clave en el mensaje")
    source, target = _endpoints(*pair)
    options = DumpOptions(tables=(PARENT,), truncate_target=False, on_error="raise")

    preview = build_preview(source, target, options)
    result = run_dump(source, target, options=options, expected_structure=preview["structure_hash"],
                      outputs_dir=tmp_path / "out", work_dir=tmp_path / "work")  # fmt: skip

    error = str(result["tables"][0]["error"])
    assert result["tables"][0]["status"] == "error", result["tables"]
    assert "…" in error and "'1'" not in error and "(1)" not in error, error


@pytest.mark.parametrize("engine", ["postgresql", "sqlserver", "oracle"])
def test_constraints_left_disabled_are_restored(engine: str, tmp_path: Path) -> None:
    """G31: el diario de util_bbdd (como el de un volcado cuyo proceso murió) permite reactivarlas después."""
    from util_bbdd import SyncDatabaseManager
    from util_bbdd.dump import ConstraintManager

    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")
    _drop(engine)
    _execute(engine, _ddl(engine))
    journal = tmp_path / "constraints_journal.json"
    try:
        with SyncDatabaseManager(engine, _params(engine), use_pool=False) as manager:
            ConstraintManager(manager.get_sqlalchemy_engine(), SCHEMAS[engine], journal_path=journal).disable_all(
                [_ident(engine, PARENT), _ident(engine, CHILD)]
            )
        assert journal.exists()

        result = restore_constraints(Endpoint(engine, _params(engine), SCHEMAS[engine]), journal)

        assert result["pending"] is False and not journal.exists()
        assert {c["status"] for c in result["constraints"]} <= {"enabled", "unverified"}, result["constraints"]
        with pytest.raises(Exception):  # noqa: B017 (la FK vuelve a estar activa: el error depende del driver)
            _execute(engine, [f"INSERT INTO {CHILD} VALUES (99, 12345)"])
    finally:
        _drop(engine)
