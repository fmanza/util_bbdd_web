"""SQL libre contra los contenedores bench (fuera del CI): lo que el guardián rechaza no deja efecto en el servidor."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from sqlalchemy import text
from util_bbdd import SyncDatabaseManager

from app.integrations.util_bbdd.catalog import build_params
from app.integrations.util_bbdd.oracle_dsn import oracle_dsn_hosts
from app.integrations.util_bbdd.probe import check_connection
from app.integrations.util_bbdd.sql import ReadOnlyViolation, check_read_only, run_free_sql
from tests.integration.test_bench_engines import BENCH, PASSWORD
from tests.integration.test_bench_explorer import _execute, _params

pytestmark = pytest.mark.integration

SQL_MODES = ("", "NO_BACKSLASH_ESCAPES", "ANSI_QUOTES", "ANSI_QUOTES,NO_BACKSLASH_ESCAPES")
TABLE = "ubw_it_guard"


@pytest.fixture(autouse=True)
def _require_password() -> None:
    if not PASSWORD:
        pytest.skip("Define UTIL_BBDD_BENCH_PASSWORD para las pruebas contra los contenedores bench")


def _root(engine: str) -> dict[str, Any]:
    """``root``: con todos los privilegios, para que lo único que frene la consulta sea la aplicación."""
    return build_params(engine, {**BENCH[engine], "user": "root", "password": PASSWORD})


def _scalar(engine: str, params: dict[str, Any], sql: str) -> Any:
    with SyncDatabaseManager(engine, params, use_pool=False) as manager:
        with manager.get_sqlalchemy_engine().connect() as connection:
            return connection.execute(text(sql)).scalar()


@pytest.fixture(params=[(e, m) for e in ("mysql", "mariadb") for m in SQL_MODES], ids=lambda p: f"{p[0]}-{p[1]}")
def mysql(request: pytest.FixtureRequest) -> Iterator[str]:
    """Servidor con ese ``sql_mode`` global; al acabar, el que tenía."""
    engine, mode = request.param
    before = _scalar(engine, _root(engine), "SELECT @@GLOBAL.sql_mode")
    with SyncDatabaseManager(engine, _root(engine), use_pool=False) as manager:
        with manager.get_sqlalchemy_engine().begin() as connection:
            connection.execute(text("SET GLOBAL sql_mode = :mode"), {"mode": mode})
            try:
                yield engine
            finally:
                connection.execute(text("SET GLOBAL sql_mode = :mode"), {"mode": before})


@pytest.mark.parametrize(
    "template",
    [
        "SELECT 'a\\' INTO OUTFILE '{path}' -- '",
        'SELECT 1 AS "a\\" INTO OUTFILE \'{path}\' -- "',
        "SELECT 1 /*! INTO OUTFILE '{path}' */",
        "SELECT 1 INTO DUMPFILE '{path}'",
    ],
)
def test_mysql_writes_no_file_with_any_sql_mode(mysql: str, template: str) -> None:
    folder = _scalar(mysql, _root(mysql), "SELECT @@secure_file_priv") or "/tmp/"  # noqa: S108
    path = f"{folder}ubw_it_{uuid.uuid4().hex}"

    result = run_free_sql(mysql, _root(mysql), template.format(path=path), limit=10, timeout=60)

    assert result.error is not None
    assert _scalar(mysql, _root(mysql), f"SELECT LOAD_FILE('{path}')") is None  # noqa: S608


def test_mysql_texts_are_read_as_the_server_does(mysql: str) -> None:
    result = run_free_sql(mysql, _root(mysql), "SELECT 'a''b /*! into */' AS v", limit=10, timeout=60)

    assert result.error is None and result.value["rows"] == [["a'b /*! into */"]]


@pytest.mark.parametrize(
    "sql",
    [
        f"SELECT 1 AS a EXEC('INSERT INTO {TABLE} VALUES (1)')",
        f"SELECT 1 AS a COMMIT INSERT INTO {TABLE} VALUES (1)",
        f"SELECT 1 AS a /* a /* b */ ' */ EXEC('INSERT INTO {TABLE} VALUES (1)') --'",
        f"SELECT * INTO {TABLE}_2 FROM {TABLE}",
        "SELECT * FROM sys.dm_os_file_exists('/etc/hostname')",
        f"SELECT NEXT VALUE FOR {TABLE}_s AS n",
        f"SELECT * FROM srv.bench.dbo.{TABLE}",
    ],
)
def test_sqlserver_has_no_effect(sql: str) -> None:
    drop = [f"DROP TABLE IF EXISTS {TABLE}", f"DROP TABLE IF EXISTS {TABLE}_2", f"DROP SEQUENCE IF EXISTS {TABLE}_s"]
    _execute("sqlserver", [*drop, f"CREATE TABLE {TABLE} (id INT)", f"CREATE SEQUENCE {TABLE}_s START WITH 1"])
    try:
        assert run_free_sql("sqlserver", _params("sqlserver"), sql, limit=10, timeout=60).error is not None
        state = f"""SELECT CONCAT((SELECT COUNT(*) FROM {TABLE}), ',', OBJECT_ID('{TABLE}_2'), ',',
            (SELECT CAST(last_used_value AS INT) FROM sys.sequences WHERE name = '{TABLE}_s'))"""  # noqa: S608
        assert _scalar("sqlserver", _params("sqlserver"), state) == "0,,"
    finally:
        _execute("sqlserver", drop)


def test_postgresql_and_oracle_have_no_effect() -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only("SELECT pg_read_file('/etc/hostname')", "postgresql")
    _execute("oracle", [f"DROP SEQUENCE {TABLE}_s"], ignore_errors=True)
    _execute("oracle", [f"CREATE SEQUENCE {TABLE}_s START WITH 1 NOCACHE"])
    last = f"SELECT last_number FROM user_sequences WHERE sequence_name = '{TABLE.upper()}_S'"  # noqa: S608
    try:
        result = run_free_sql("oracle", _params("oracle"), f"SELECT {TABLE}_s.NEXTVAL FROM dual", limit=1, timeout=60)
        assert result.error is not None and _scalar("oracle", _params("oracle"), last) == 1
    finally:
        _execute("oracle", [f"DROP SEQUENCE {TABLE}_s"])


@pytest.mark.parametrize(
    "dsn",
    [
        "{host}:{port}/{service}",
        "tcp://{host}:{port}/{service}",
        "(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST={host})(PORT={port}))(CONNECT_DATA=(SERVICE_NAME={service})))",
        "(DESCRIPTION=(ADDRESS_LIST=(ADDRESS=(PROTOCOL=TCP)(HOST={host})(PORT={port})))"
        "(CONNECT_DATA=(SERVICE_NAME={service})))",
    ],
)
def test_oracle_connects_to_the_host_that_was_checked(dsn: str) -> None:
    bench = BENCH["oracle"]
    dsn = dsn.format(host=bench["host"], port=bench["port"], service=bench["service_name"])

    assert oracle_dsn_hosts(dsn) == [bench["host"]]
    params = build_params("oracle", {"user": bench["user"], "password": PASSWORD, "dsn": dsn})
    assert check_connection("oracle", params, timeout=60).ok


def test_oracle_database_link_is_not_followed() -> None:
    """Enlace al propio servidor: sin el guardián, la consulta remota devuelve datos."""
    bench = BENCH["oracle"]
    link = f"{TABLE}_l"
    # ``bench`` no puede crear enlaces.
    system = build_params("oracle", {**bench, "user": "system", "password": PASSWORD})
    manager = SyncDatabaseManager("oracle", system, use_pool=False)
    drop = text(f"BEGIN EXECUTE IMMEDIATE 'DROP DATABASE LINK {link}'; EXCEPTION WHEN OTHERS THEN NULL; END;")
    with manager, manager.get_sqlalchemy_engine().begin() as connection:
        connection.execute(drop)
        connection.exec_driver_sql(
            f"""CREATE DATABASE LINK {link} CONNECT TO {bench["user"]} IDENTIFIED BY "{PASSWORD}"
            USING 'localhost:1521/{bench["service_name"]}'"""
        )
    try:
        for sql in (
            f"SELECT 7 FROM dual@{link}",  # noqa: S608
            f"SELECT 7 FROM dual @ {link}",  # noqa: S608
            f'SELECT 7 FROM "DUAL"@"{link.upper()}"',  # noqa: S608
            f"SELECT 7, q'[a'b]' x FROM dual@{link} -- '",  # noqa: S608
        ):
            assert _scalar("oracle", system, sql) == 7
            result = run_free_sql("oracle", system, sql, limit=1, timeout=60)
            assert result.error is not None and "integrations.sql.database_link" in repr(result), sql
        allowed = "SELECT q'[l'ana@ejemplo.es]' x, 'a@b' y FROM dual -- c@d"
        assert run_free_sql("oracle", system, allowed, limit=1, timeout=60).error is None
    finally:
        with manager, manager.get_sqlalchemy_engine().begin() as connection:
            connection.execute(drop)
