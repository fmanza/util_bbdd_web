"""Guardián de solo lectura (``sqlglot``), plantillas de queries nombradas y serialización de celdas."""

from __future__ import annotations

import datetime as dt
import decimal
import time
import uuid

import pytest

from app.integrations.util_bbdd.sql import (
    _ORACLE_TOKEN,
    MAX_CELL_CHARS,
    PARAM_VALUE,
    ReadOnlyViolation,
    _check_tsql,
    _engine_message,
    check_read_only,
    check_template,
    template_params,
    to_cell,
)

ENGINES = ["postgresql", "mysql", "mariadb", "oracle", "sqlserver", "sqlite"]

ALLOWED = [
    "SELECT 1",
    "select * from t where a = 'DROP TABLE x'",
    "SELECT a FROM t UNION SELECT b FROM u",
    "WITH c AS (SELECT 1 AS x) SELECT x FROM c",
    "SELECT * FROM t /* ; DELETE FROM t */",
    "SELECT count(*) FROM t GROUP BY a HAVING count(*) > 1 ORDER BY 1",
    "(SELECT 1)",
]

REJECTED = [
    "INSERT INTO t VALUES (1)",
    "UPDATE t SET a = 1",
    "DELETE FROM t",
    "DROP TABLE t",
    "CREATE TABLE x (a INT)",
    "ALTER TABLE t ADD c INT",
    "TRUNCATE TABLE t",
    "SELECT 1; DROP TABLE t",
    "SELECT 1; SELECT 2",
    "GRANT SELECT ON t TO u",
    "",
    "   ",
]


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("sql", ALLOWED)
def test_read_queries_are_allowed(engine: str, sql: str) -> None:
    check_read_only(sql, engine)


@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize("sql", REJECTED)
def test_writes_and_multiple_statements_are_rejected(engine: str, sql: str) -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only(sql, engine)


@pytest.mark.parametrize(
    ("engine", "sql"),
    [
        ("postgresql", "WITH a AS (DELETE FROM t RETURNING *) SELECT * FROM a"),
        ("postgresql", "SELECT * FROM t FOR UPDATE"),
        ("postgresql", "COPY t TO STDOUT"),
        ("postgresql", "SET search_path TO x"),
        ("postgresql", "SELECT * INTO nueva FROM t"),
        ("sqlserver", "SELECT * INTO nueva FROM t"),
        ("sqlserver", "EXEC sp_who"),
        ("mysql", "SELECT * FROM t LOCK IN SHARE MODE"),
        ("mysql", "LOAD DATA INFILE 'x' INTO TABLE t"),
        ("oracle", "MERGE INTO t USING s ON (t.id = s.id) WHEN MATCHED THEN UPDATE SET t.a = s.a"),
        ("sqlite", "PRAGMA writable_schema = 1"),
        ("sqlite", "ATTACH DATABASE '/data/config.db' AS c"),
        ("postgresql", "BEGIN"),
        ("postgresql", "COMMIT"),
    ],
)
def test_evasions_are_rejected(engine: str, sql: str) -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only(sql, engine)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM t EXEC('x')",
        "SELECT a FROM t EXECUTE('x')",
        "SELECT * FROM t eXeC ('x')",
        "SELECT * FROM t/**/EXEC('x')",
        "SELECT * FROM t -- nota\nEXEC('x')",
        "SELECT 1COMMIT",
        "SELECT 0x1PRINT",
        "SELECT * FROM t COMMIT",
        "SELECT * FROM [a]]b] EXEC('x')",
        "SELECT 'it''s' FROM t EXEC('x')",
        "SELECT * FROM t MERGE",
        "SELECT * FROM t USE",
        "SELECT * FROM t /* a /* b */ ' */ EXEC('x') --'",
        "SELECT * FROM t -- \r '\nEXEC('x') --'",
        "SELECT * FROM OPENROWSET('SQLNCLI', 's', 'SELECT 1')",
        "SELECT * FROM OPENQUERY(s, 'SELECT 1')",
        "SELECT * FROM OPENDATASOURCE('SQLNCLI', 's').d.dbo.t",
    ],
)
def test_sqlserver_second_statement_or_external_source_is_rejected(sql: str) -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only(sql, "sqlserver")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT [exec], \"commit\", 'EXEC(1)' AS x FROM [update]",
        "SELECT * FROM t -- exec commit\nWHERE a = 1 /* use merge delete */",
        "SELECT executed, exec_count, update_date, t1commit FROM sys.dm_exec_sessions",
        "SELECT * FROM a INNER MERGE JOIN b ON a.id = b.id",
        "SELECT * FROM a ORDER BY id OFFSET 5 ROWS FETCH NEXT 5 ROWS ONLY",
        "SELECT TOP 5 1e3, 0xFF, N'ñ', $1 FROM t WITH (NOLOCK)\r\nWHERE x IN (1.5, .5)",
        "SELECT * FROM t OPTION (MAXDOP 1)",
        "SELECT IIF(a = 1, 'x', 'y') FROM t FOR JSON AUTO",
        "SELECT * FROM t OPTION (USE HINT ('DISABLE_OPTIMIZED_PLAN_FORCING'), MAXDOP 1)",
        "SELECT x.c.value('.', 'INT') FROM t CROSS APPLY dbo.t.datos.nodes('/a') AS x(c)",
    ],
)
def test_sqlserver_reserved_words_inside_names_texts_and_hints_are_allowed(sql: str) -> None:
    check_read_only(sql, "sqlserver")


def test_reserved_word_check_is_only_for_sqlserver() -> None:
    check_read_only("SELECT a AS print FROM t", "sqlite")


def test_sqlserver_check_is_linear_with_unclosed_texts() -> None:
    start = time.perf_counter()
    _check_tsql("SELECT 1 " + "'" * 99_999 + "[" * 99_999 + "a " * 50_000)
    assert time.perf_counter() - start < 5


def test_hsqldb_has_no_free_sql() -> None:
    with pytest.raises(ReadOnlyViolation) as info:
        check_read_only("SELECT 1", "hsqldb")
    assert "no está disponible" in info.value.msg.render("es")


def test_template_params_and_validation() -> None:
    assert template_params("SELECT * FROM {schema}.{tabla} WHERE id > {min} AND x = {tabla}") == [
        "schema",
        "tabla",
        "min",
    ]
    assert check_template("SELECT COUNT(*) FROM {tabla}", "postgresql") == ["tabla"]
    with pytest.raises(ValueError):
        template_params("SELECT {0}")
    with pytest.raises(ValueError):
        template_params("SELECT {a.b}")
    with pytest.raises(ValueError):
        template_params("SELECT {")
    with pytest.raises(ReadOnlyViolation):
        check_template("DELETE FROM {tabla}", "postgresql")


@pytest.mark.parametrize("value", ["tabla", "esquema_1", "HR$EMP", "42", "-3.5", "_x"])
def test_param_values_allowed(value: str) -> None:
    assert PARAM_VALUE.fullmatch(value)


@pytest.mark.parametrize("value", ["a b", "x;y", "1 OR 1=1", "'x'", "t--", "a.b", "", "1e5", "/*"])
def test_param_values_rejected(value: str) -> None:
    assert not PARAM_VALUE.fullmatch(value)


def test_cells_are_json_safe_and_truncated() -> None:
    assert to_cell(decimal.Decimal("10.50")) == "10.50"
    assert to_cell(dt.date(2026, 10, 22)) == "2026-10-22"
    assert to_cell(dt.datetime(2026, 10, 22, 8, 0, tzinfo=dt.UTC)) == "2026-10-22T08:00:00+00:00"
    assert to_cell(uuid.UUID(int=1)) == "00000000-0000-0000-0000-000000000001"
    assert to_cell(b"\x01\xff") == "0x01ff"
    assert to_cell(float("nan")) == "nan"
    assert to_cell(None) is None and to_cell(True) is True and to_cell(3) == 3
    long = to_cell("x" * (MAX_CELL_CHARS + 10))
    assert isinstance(long, str) and len(long) == MAX_CELL_CHARS + 1


def test_engine_message_drops_urls_and_sql() -> None:
    class Orig(Exception):
        pass

    exc = Exception("ignored")
    exc.orig = Orig(  # type: ignore[attr-defined]
        'relation "x" does not exist postgresql://u:secreta@h/db\nLINE 1: SELECT * FROM x'
    )

    message = _engine_message(exc)

    assert "secreta" not in message
    assert message.startswith('relation "x" does not exist')
    assert "LINE 1" not in message


def test_run_read_only_uses_execute_custom_result(tmp_path: object) -> None:
    """Contrato G42 (util_bbdd 5.0.0, W-8.2): ``execute_custom_result`` da las cabeceras también sin filas y con nombres
    repetidos, ``max_rows`` corta y ``read_only`` bloquea las escrituras aunque se salte el guardián."""
    import sqlite3
    from pathlib import Path

    from util_bbdd import SyncDatabaseManager

    from app.integrations.util_bbdd.catalog import build_params
    from app.integrations.util_bbdd.isolated import PublicError
    from app.integrations.util_bbdd.sql import _run_read_only

    database = Path(str(tmp_path)) / "x.db"
    con = sqlite3.connect(database)
    con.executescript("CREATE TABLE t (id INTEGER, v TEXT); INSERT INTO t VALUES (1, 'a'), (2, 'b'), (3, 'c');")
    con.close()

    with SyncDatabaseManager("sqlite", build_params("sqlite", {"database": str(database)}), use_pool=False) as manager:
        page = _run_read_only(manager, "SELECT id, v FROM t ORDER BY id", 2, 30)
        empty = _run_read_only(manager, "SELECT id, v FROM t WHERE id < 0", 10, 30)
        repeated = _run_read_only(manager, "SELECT 1 AS a, 2 AS a", 10, 30)
        with pytest.raises(PublicError) as info:
            _run_read_only(manager, "DELETE FROM t", 10, 30)

    assert page["columns"] == ["id", "v"] and page["rows"] == [[1, "a"], [2, "b"]]
    assert page["truncated"] is True and page["row_count"] == 2
    assert empty["columns"] == ["id", "v"] and empty["rows"] == [] and empty["truncated"] is False
    assert repeated["columns"] == ["a", "a"] and repeated["rows"] == [[1, 2]]
    assert info.value.code == "query_error" and "readonly" in info.value.msg.render("es").lower()
    con = sqlite3.connect(database)
    try:
        assert con.execute("SELECT COUNT(*) FROM t").fetchone() == (3,)  # el motor bloqueó el DELETE (G19)
    finally:
        con.close()


def test_free_sql_task_leaves_the_oracledb_defaults_alone(tmp_path: object) -> None:
    """G44 (util_bbdd 5.1.0, W-9.1): la precisión de ``NUMBER`` de Oracle la da util_bbdd con un conversor en el cursor;
    la web ya no cambia ``oracledb.defaults`` (antes, ``fetch_decimals`` en el subproceso)."""
    import sqlite3
    from pathlib import Path

    import oracledb

    from app.integrations.util_bbdd.catalog import build_params
    from app.integrations.util_bbdd.sql import free_sql_task

    database = Path(str(tmp_path)) / "x.db"
    con = sqlite3.connect(database)
    con.executescript("CREATE TABLE t (id INTEGER); INSERT INTO t VALUES (1);")
    con.close()
    before = (oracledb.defaults.fetch_decimals, oracledb.defaults.fetch_lobs)

    result = free_sql_task("sqlite", build_params("sqlite", {"database": str(database)}), "SELECT id FROM t", 10, 30)

    assert result["rows"] == [[1]]
    assert (oracledb.defaults.fetch_decimals, oracledb.defaults.fetch_lobs) == before == (False, True)


@pytest.mark.parametrize("engine", ["postgresql", "mysql", "mariadb", "oracle", "sqlserver", "sqlite"])
def test_unclosed_text_is_a_parse_error(engine: str) -> None:
    """util_bbdd 10.2.0 (G106): antes salía ``TokenError`` de sqlglot, un error interno para el usuario."""
    with pytest.raises(ReadOnlyViolation) as info:
        check_read_only("SELECT 'abc", engine)
    assert info.value.msg.key == "integrations.sql.parse_error"


@pytest.mark.parametrize("engine", ["mysql", "mariadb"])
@pytest.mark.parametrize("sql", ["SELECT 1 /*!50000 INTO OUTFILE '/tmp/x' */", "SELECT 1 /*M!100000 , 2 */"])
def test_executable_comments_are_rejected(engine: str, sql: str) -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only(sql, engine)
    check_read_only("SELECT /*+ MAX_EXECUTION_TIME(1000) */ 1 /* nota */", engine)


@pytest.mark.parametrize(
    "call",
    [
        "dblink_exec('c', 'x')",
        "public.dblink_exec('c', 'x')",
        "\"dblink_exec\"('c', 'x')",
        "DBLINK('c', 'x')",
        "pg_read_file('x')",
        "pg_catalog.pg_terminate_backend(1)",
        "lo_export(1, 'x')",
        "query_to_xml('SELECT 1', true, true, '')",
        "set_config('a', 'b', false)",
    ],
)
def test_postgresql_functions_with_effects_are_rejected(call: str) -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only(f"SELECT {call}", "postgresql")
    with pytest.raises(ReadOnlyViolation):
        check_read_only(f"WITH c AS (SELECT 1 AS a) SELECT a FROM c WHERE ({call}) IS NULL", "postgresql")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT dblink_exec FROM t",
        "SELECT 'dblink_exec(1)' AS a",
        "SELECT pg_size_pretty(pg_total_relation_size('t')), current_setting('x'), pg_backend_pid()",
        "SELECT pg_get_viewdef('v'::regclass), to_tsvector('a'), xmlagg(x) FROM t",
        "SELECT * FROM pg_stat_replication",
    ],
)
def test_postgresql_reads_are_still_allowed(sql: str) -> None:
    check_read_only(sql, "postgresql")


@pytest.mark.parametrize("engine", ["mysql", "mariadb"])
@pytest.mark.parametrize(
    "sql",
    [
        # Con ``NO_BACKSLASH_ESCAPES`` la barra no escapa; con ``ANSI_QUOTES`` las comillas dobles delimitan nombres.
        "SELECT 'a\\' INTO OUTFILE '/tmp/x' -- '",
        "SELECT 'a\\' INTO DUMPFILE '/tmp/x' # '",
        "SELECT 'a\\' /*! INTO OUTFILE '/tmp/x' */ -- '",
        "SELECT 'a\\' iNtO/**/OUTFILE '/tmp/x' -- '",
        "SELECT 'a\\', 1.5INTO OUTFILE '/tmp/x' -- '",
        "SELECT 'a\\', 1e5INTO OUTFILE '/tmp/x' -- '",
        'SELECT 1 AS "a\\" INTO OUTFILE \'/tmp/x\' -- "',
        "SELECT LOAD_FILE('/etc/hostname')",
        "SELECT load_file /**/ ('/etc/hostname')",
        "SELECT `load_file`('/etc/hostname')",
        "SELECT 'a\\', LOAD_FILE('/etc/hostname') -- '",
    ],
)
def test_mysql_files_are_rejected_with_any_sql_mode(engine: str, sql: str) -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only(sql, engine)


@pytest.mark.parametrize("engine", ["mysql", "mariadb"])
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT '/*! no es un comentario */' AS a",
        "SELECT 'it\\'s', 'it''s', \"dice \"\"hola\"\"\", 'a\\\\' FROM t",
        "SELECT 'INSERT INTO t', \"SELECT 1 INTO OUTFILE\" FROM t -- into\nWHERE a = 1 # into",
        "SELECT `into`, into_date, load_file FROM t /* into outfile */",
        "SELECT a--1, 5 - -1, 1e3, 0xFF, .5 FROM t",
    ],
)
def test_mysql_reads_are_still_allowed(engine: str, sql: str) -> None:
    check_read_only(sql, engine)


@pytest.mark.parametrize("engine", ["mysql", "mariadb"])
def test_a_comment_needs_a_space_after_the_dashes_in_mysql(engine: str) -> None:
    """``--INTO`` y ``--`` con un espacio de Unicode no abren un comentario en el servidor."""
    for sql in ("SELECT 1 --INTO OUTFILE 'x'", "SELECT 1 --\u2003INTO OUTFILE 'x'"):
        with pytest.raises(ReadOnlyViolation):
            check_read_only(sql, engine)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM sys.dm_os_file_exists('C:\\x')",
        "SELECT * FROM sys.[dm_os_enumerate_filesystem]('C:\\', '*')",
        "SELECT * FROM SYS.FN_TRACE_GETTABLE ('C:\\x.trc', 1)",
        "SELECT * FROM [sys].[fn_xe_file_target_read_file]/**/('x', null, null, null)",
        "SELECT * FROM sys.fn_get_audit_file('x', default, default)",
        "SELECT * FROM sys.\uff46n_trace_gettable('x', 1)",
        "SELECT NEXT VALUE FOR dbo.s",
        "SELECT NEXT/**/VALUE\nFOR s AS n",
        "SELECT * FROM srv.db.dbo.t",
        "SELECT a.id FROM t JOIN [srv].[db].dbo.t AS a ON a.id = t.id",
        "SELECT * FROM srv...t",
        "SELECT (SELECT COUNT(*) FROM srv.db..t) AS n",
    ],
)
def test_sqlserver_files_sequences_and_linked_servers_are_rejected(sql: str) -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only(sql, "sqlserver")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT db.dbo.t.id FROM db.dbo.t",
        "SELECT * FROM db..t",
        "SELECT 'srv.db.dbo.t', fn_trace_gettable, next, value FROM t",
        "SELECT name, current_value FROM sys.sequences",
    ],
)
def test_sqlserver_names_of_up_to_three_parts_are_allowed(sql: str) -> None:
    check_read_only(sql, "sqlserver")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT s.NEXTVAL FROM dual",
        'SELECT a.s."NEXTVAL" FROM dual',
        "SELECT s.nextval n FROM t",
    ],
)
def test_oracle_sequences_do_not_advance(sql: str) -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only(sql, "oracle")
    check_read_only("SELECT 's.NEXTVAL', nextval, s.CURRVAL FROM t", "oracle")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM t@l",
        "SELECT * FROM e.t@l.dominio.es",
        "SELECT * FROM t @ l",
        "SELECT * FROM t/* */@/* */l",
        'SELECT * FROM "t"@"l"',
        "SELECT * FROM a WHERE EXISTS (SELECT 1 FROM b@l)",
        "WITH x AS (SELECT * FROM t@l) SELECT * FROM x",
        "SELECT f@l(1) FROM dual",
        "SELECT p.f@l(1) FROM dual",
        "SELECT s.nextval@l FROM dual",
        "SELECT s.currval@l FROM dual",
        # Un texto que acaba antes de lo que parece.
        "SELECT 'a\\' x, t.* FROM t@l -- '",
        "SELECT q'[a'b]' x, t.* FROM t@l -- '",
        "SELECT nq'{a'b}' x, t.* FROM t@l -- '",
        "SELECT Q'!a'b!' x, t.* FROM t@l -- '",
        "SELECT q''a'' x FROM dual",
        # Un retorno de carro suelto: no se sabe si acaba el comentario.
        "SELECT * --\r FROM t@l --\n FROM t",
        "SELECT * --\r '\n FROM t",
    ],
)
def test_oracle_database_links_are_rejected(sql: str) -> None:
    with pytest.raises(ReadOnlyViolation):
        check_read_only(sql, "oracle")


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM t WHERE correo = 'ana@ejemplo.es'",
        "SELECT * FROM t WHERE correo LIKE '%''@%'",
        "SELECT q'[l'ana@ejemplo.es]' x FROM dual",
        "SELECT nq'<ana@ejemplo.es>' x FROM dual",
        'SELECT "a@b" FROM t',
        "SELECT 1 /* a@b */ FROM t -- c@d\r\n",
        "SELECT 1 -- c@d",
    ],
)
def test_oracle_at_sign_in_texts_names_and_comments_is_allowed(sql: str) -> None:
    check_read_only(sql, "oracle")


def test_oracle_check_is_linear() -> None:
    started = time.monotonic()
    for piece in ("q'[", "nq'!a", "'", '"', "/*", "--", "a@".replace("@", " ")):
        list(_ORACLE_TOKEN.finditer(piece * 20_000))
    assert time.monotonic() - started < 5


@pytest.mark.parametrize(
    ("engine", "sql", "key"),
    [
        ("sqlserver", "SELECT * FROM srv.db.dbo.t", "integrations.sql.linked_server"),
        ("oracle", "SELECT * FROM t@l", "integrations.sql.database_link"),
        ("sqlserver", "SELECT NEXT VALUE FOR s", "integrations.sql.forbidden_node"),
        ("oracle", "SELECT s.NEXTVAL FROM dual", "integrations.sql.forbidden_node"),
        ("mysql", "SELECT LOAD_FILE('x')", "integrations.sql.forbidden_node"),
    ],
)
def test_util_bbdd_rejections_have_their_message(engine: str, sql: str, key: str) -> None:
    """util_bbdd 11.2.1 (G109): las hace la librería y la web pone el texto."""
    with pytest.raises(ReadOnlyViolation) as info:
        check_read_only(sql, engine)
    assert info.value.msg.key == key
