"""SQL de solo lectura (Fase 4): guardián con ``sqlglot``, ejecución acotada y queries nombradas de util_bbdd.

Defensa en capas (el dominio comprueba además el permiso del usuario y que la conexión sea ``read_only``):

1. :func:`check_read_only`: una única sentencia ``SELECT``/``UNION``/``WITH … SELECT`` sin DML, DDL, ``INTO``,
   bloqueos ni comandos en ningún nodo (también dentro de CTE), ni funciones, secuencias o servidores ajenos que la
   transacción de solo lectura no frena. Lo comprueba ``validate_read_only`` de util_bbdd (completo desde 11.2.1, G109)
   y, donde un error de lectura del SQL saldría más caro, también la web con su propio analizador: en SQL Server, que no
   tiene esa transacción (:func:`_check_tsql`), y en los enlaces de Oracle a otra base (:func:`_check_oracle`).
2. Transacción de solo lectura en el motor con ``execute_custom_result(read_only=True)`` de util_bbdd 5.0.0 (GAPS G19,
   G42): PostgreSQL, MySQL/MariaDB, Oracle y SQLite (``query_only``); en SQL Server, una transacción que se deshace.
3. ``max_rows=limit + 1`` (G20), timeout del subproceso y corte en el servidor: ``statement_timeout`` en PostgreSQL y,
   desde util_bbdd 8.1.0, ``max_execution_time``/``max_statement_time`` en MySQL/MariaDB (``QueryTimeoutError``, de
   categoría ``timeout``: 504 como el del subproceso).

``execute_custom_result`` usa la conexión del driver, no SQLAlchemy. Desde util_bbdd 5.1.0 (G44) da en Oracle los
``NUMBER`` sin pasar por ``float`` (``Decimal`` con decimales, ``int`` si es entero; ``FLOAT`` sigue siendo ``float``).
Los nombres de columna son los del driver (en Oracle, en mayúsculas).
util_bbdd 4.6.0 valida además todos los parámetros interpolados de las queries nombradas (G18), con la misma regla que
``PARAM_VALUE``, que se mantiene.
"""

from __future__ import annotations

import datetime as dt
import decimal
import json
import re
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any, Final

from app.i18n import LocalizedError, Msg
from app.integrations.util_bbdd.isolated import PublicError, TaskResult, run_isolated

#: Dialecto de ``sqlglot`` por motor; HSQLDB no tiene y no admite SQL libre.
DIALECTS: Final[dict[str, str]] = {
    "postgresql": "postgres",
    "mysql": "mysql",
    "mariadb": "mysql",
    "oracle": "oracle",
    "sqlserver": "tsql",
    "sqlite": "sqlite",
}
#: Motores sin transacción de solo lectura: la UI avisa de que dependen del guardián.
WITHOUT_READ_ONLY_TRANSACTION: Final = frozenset({"sqlserver"})

MAX_CELL_CHARS: Final = 2000
MAX_ENGINE_MESSAGE: Final = 300
#: Valores admitidos en los parámetros de una query nombrada (``str.format`` de util_bbdd los interpola en crudo,
#: GAPS G18): identificadores o números.
PARAM_VALUE: Final = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_$#]{0,127}|-?\d{1,18}(?:\.\d{1,18})?)$")


class ReadOnlyViolation(LocalizedError, ValueError):
    """El SQL no es una única sentencia de lectura (``msg``: el motivo para el usuario)."""


class InvalidTemplateError(LocalizedError, ValueError):
    """Plantilla de query nombrada mal formada (``msg``: el motivo para el usuario)."""


#: Mensaje para el usuario de cada código de ``validate_read_only`` (util_bbdd 7.1.0, G65).
_READ_ONLY_MESSAGES: Final[dict[str, str]] = {
    "SQL_READ_ONLY_PARSE_ERROR": "integrations.sql.parse_error",
    "SQL_READ_ONLY_SINGLE_STATEMENT": "integrations.sql.single_statement",
    "SQL_READ_ONLY_NOT_A_QUERY": "integrations.sql.select_only",
    "SQL_READ_ONLY_FORBIDDEN_NODE": "integrations.sql.forbidden_node",
}
#: Nodos de ``SQL_READ_ONLY_FORBIDDEN_NODE`` con un mensaje propio (util_bbdd 11.2.1).
_NODE_MESSAGES: Final[dict[str, str]] = {
    "LinkedServer": "integrations.sql.linked_server",
    "DatabaseLink": "integrations.sql.database_link",
}


#: Palabras reservadas de T-SQL que empiezan una sentencia o abren otro origen de datos. Al ser reservadas, fuera de
#: textos, comentarios y nombres entre corchetes o comillas no pueden ser un nombre ni un alias.
_TSQL_FORBIDDEN: Final = frozenset(
    """
    ALTER BACKUP BEGIN BREAK CHECKPOINT CLOSE COMMIT CREATE DBCC DEALLOCATE DECLARE DELETE DENY DROP DUMP EXEC EXECUTE
    EXIT GOTO GRANT IF INSERT INTO KILL LOAD OPEN OPENDATASOURCE OPENQUERY OPENROWSET PRINT RAISERROR READTEXT
    RECONFIGURE RESTORE RETURN REVERT REVOKE ROLLBACK SAVE SET SHUTDOWN TRUNCATE UPDATE UPDATETEXT WAITFOR WHILE
    WRITETEXT
    """.split()
)
#: Reservadas que también aparecen en una consulta, solo delante de estas (``MERGE JOIN``, ``OPTION (USE HINT …)``).
_TSQL_ONLY_BEFORE: Final[dict[str, frozenset[str]]] = {
    "MERGE": frozenset({"JOIN", "UNION"}),
    "USE": frozenset({"HINT", "PLAN"}),
}
#: Un comentario que contiene otro no encaja en ``skip`` y cae en ``nested``.
_TSQL_TOKEN: Final = re.compile(
    r"""
    (?P<skip>\s+ | --[^\n]* | /\*(?:(?!/\*|\*/).)*+(?:\*/|\Z))
    | (?P<nested>/\*)
    | (?P<quoted>'(?:[^']|'')*+(?:'|\Z) | "(?:[^"]|"")*+(?:"|\Z) | \[(?:[^\]]|\]\])*+(?:\]|\Z))
    | (?P<word>[^\W\d][\w@$\#]* | [@\#][\w@$\#]*)
    | 0x[0-9a-f]* | \d+(?:e[+-]?\d+)? | .
    """,
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)
#: Saltos de línea que no todos los analizadores dan por final de un comentario ``--``.
_ODD_LINE_BREAK: Final = re.compile("\r(?!\n)|[\x85\u2028\u2029]")


def _check_tsql(sql: str) -> None:
    """T-SQL no exige ``;`` entre sentencias y no tiene transacción de solo lectura: se rechaza cualquier palabra
    reservada que empiece otra sentencia y los orígenes de datos externos (GAPS G106).

    Raises:
        ReadOnlyViolation: Con la palabra encontrada.
    """
    if _ODD_LINE_BREAK.search(sql):
        raise ReadOnlyViolation(Msg("integrations.sql.parse_error"))
    tokens = [match for match in _TSQL_TOKEN.finditer(sql) if match.lastgroup != "skip"]
    if any(token.lastgroup == "nested" for token in tokens):
        raise ReadOnlyViolation(Msg("integrations.sql.parse_error"))
    words = [token.group().upper() if token.lastgroup == "word" else "" for token in tokens]
    for word, following in zip(words, [*words[1:], ""], strict=True):
        allowed_before = _TSQL_ONLY_BEFORE.get(word)
        if word in _TSQL_FORBIDDEN or (allowed_before is not None and following not in allowed_before):
            raise ReadOnlyViolation(Msg("integrations.sql.forbidden_node", node=word))


#: Oracle: los textos no tienen escapes, salvo la comilla doblada, y ``q'[…]'`` acaba en su propio delimitador.
_ORACLE_TOKEN: Final = re.compile(
    r"""
    (?P<comment>--[^\n]*) | /\*(?:(?!\*/).)*+(?:\*/|\Z)
    | (?P<ambiguous>n?q'')
    | n?q'(?:\[.*?(?:\]'|\Z) | \{.*?(?:\}'|\Z) | <.*?(?:>'|\Z) | \(.*?(?:\)'|\Z) | (?P<mark>[^\s\[{<(]).*?(?:(?P=mark)'|\Z))
    | '(?:[^']|'')*+(?:'|\Z) | "[^"]*+(?:"|\Z)
    | [^\W\d][\w$\#]*
    | (?P<link>@)
    | .
    """,
    re.IGNORECASE | re.DOTALL | re.VERBOSE,
)


def _check_oracle(sql: str) -> None:
    """Rechaza los enlaces a otra base (``tabla@enlace``, también en funciones y secuencias). ``sqlglot`` no lee ``q''…''``
    ni un retorno de carro suelto como Oracle, y ahí podría esconderse uno.

    Raises:
        ReadOnlyViolation: Hay alguno, o no se sabe dónde acaba un comentario o un texto.
    """
    for token in _ORACLE_TOKEN.finditer(sql):
        # El carácter siguiente al comentario distingue un final de línea de Windows de un retorno de carro suelto.
        odd = token.lastgroup == "comment" and _ODD_LINE_BREAK.search(sql[token.start() : token.end() + 1])
        if odd or token.lastgroup == "ambiguous":
            raise ReadOnlyViolation(Msg("integrations.sql.parse_error"))
        if token.lastgroup == "link":
            raise ReadOnlyViolation(Msg("integrations.sql.database_link"))


def check_read_only(sql: str, db_type: str) -> None:
    """Valida que ``sql`` sea una única sentencia de lectura (``validate_read_only`` de util_bbdd, G65 y G109).

    Es la primera defensa: el SQL se ejecuta además en una transacción de solo lectura donde el motor la tiene.

    Raises:
        ReadOnlyViolation: Con un motivo para el usuario.
    """
    from util_bbdd.exceptions import InvalidArgumentError
    from util_bbdd.validators import validate_read_only

    if db_type not in DIALECTS:
        raise ReadOnlyViolation(Msg("integrations.sql.engine_unsupported", db_type=db_type))
    try:
        validate_read_only(sql, db_type)
    except InvalidArgumentError as exc:
        node = str(exc.params.get("node", ""))
        key = _NODE_MESSAGES.get(node) or _READ_ONLY_MESSAGES.get(exc.code, "integrations.sql.select_only")
        raise ReadOnlyViolation(Msg(key, node=node) if key.endswith("forbidden_node") else Msg(key)) from None
    if db_type == "sqlserver":
        _check_tsql(sql)
    elif db_type == "oracle":
        _check_oracle(sql)


def template_params(sql_template: str) -> list[str]:
    """Nombres ``{param}`` de una plantilla de util_bbdd (en orden y sin repetir).

    Raises:
        InvalidTemplateError: Plantilla mal formada (índices posicionales o atributos).
        ValueError: Llaves sin cerrar (lo lanza ``string.Formatter``, con su texto en inglés).
    """
    from string import Formatter

    names: list[str] = []
    for _, field, _, _ in Formatter().parse(sql_template):
        if field is None:
            continue
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", field):
            raise InvalidTemplateError(Msg("integrations.sql.invalid_template_param", field=field))
        if field not in names:
            names.append(field)
    return names


def check_template(sql_template: str, db_type: str) -> list[str]:
    """Valida una plantilla de query nombrada: parámetros bien formados y SQL de solo lectura con valores de prueba.

    Returns:
        Nombres de los parámetros.

    Raises:
        ValueError, ReadOnlyViolation.
    """
    names = template_params(sql_template)
    check_read_only(sql_template.format(**dict.fromkeys(names, "x")), db_type)
    return names


# --- serialización -----------------------------------------------------------------------------------------------


def to_cell(value: Any) -> str | int | float | bool | None:
    """Valor de una celda a tipos JSON, con el texto truncado a ``MAX_CELL_CHARS``."""
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        return value if value == value and value not in (float("inf"), float("-inf")) else str(value)
    if isinstance(value, decimal.Decimal):
        return str(value)
    if isinstance(value, dt.datetime | dt.date | dt.time):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, bytes | bytearray | memoryview):
        raw = bytes(value)
        text = "0x" + raw[: MAX_CELL_CHARS // 2].hex()
        return text + ("…" if len(raw) > MAX_CELL_CHARS // 2 else "")
    text = (
        value
        if isinstance(value, str)
        else (json.dumps(value, default=str) if isinstance(value, dict | list) else str(value))
    )
    return text if len(text) <= MAX_CELL_CHARS else text[:MAX_CELL_CHARS] + "…"


def _engine_message(exc: BaseException) -> str:
    """Primera línea del mensaje del motor, sin URL ni parámetros de SQLAlchemy, recortada."""
    original = getattr(exc, "orig", None) or exc
    text = str(original).strip().splitlines()[0] if str(original).strip() else type(original).__name__
    text = re.sub(r"\b[a-z][a-z0-9+]*://\S+", "[url]", text)  # nunca una URL de conexión
    text = text.split("[SQL:")[0].split("(Background on this error")[0].strip()
    return text[:MAX_ENGINE_MESSAGE]


# --- ejecución de solo lectura (en el subproceso) ----------------------------------------------------------------


def _run_read_only(manager: Any, sql: str, limit: int, timeout: float) -> dict[str, Any]:
    from util_bbdd.exceptions import DatabaseOperationError

    start = time.monotonic()
    try:
        result = manager.execute_custom_result(sql, timeout=timeout, read_only=True, max_rows=limit + 1)
    except DatabaseOperationError as exc:
        raise PublicError(
            code="query_error", msg=Msg("integrations.sql.engine_error", reason=_engine_message(exc.__cause__ or exc))
        ) from None
    rows = [[to_cell(v) for v in row] for row in result.rows[:limit]]
    return {
        "columns": [str(c) for c in result.columns],
        "rows": rows,
        "truncated": len(result.rows) > limit,
        "row_count": len(rows),
        "duration_ms": int((time.monotonic() - start) * 1000),
    }


def free_sql_task(db_type: str, conn_params: dict[str, Any], sql: str, limit: int, timeout: float) -> dict[str, Any]:
    """Tarea del subproceso: guardián + ejecución de solo lectura."""
    from util_bbdd import SyncDatabaseManager

    try:
        check_read_only(sql, db_type)
    except ReadOnlyViolation as exc:
        raise PublicError(code="not_read_only", msg=exc.msg) from None
    with SyncDatabaseManager(db_type, conn_params, use_pool=False) as manager:
        return _run_read_only(manager, sql, limit, timeout)


def named_query_task(
    db_type: str,
    conn_params: dict[str, Any],
    name: str,
    sql_template: str,
    params: dict[str, str],
    limit: int,
    timeout: float,
) -> dict[str, Any]:
    """Tarea del subproceso: resuelve con util_bbdd (``queries_file`` temporal + ``resolve_query``), pasa el guardián
    sobre el SQL final y lo ejecuta en solo lectura."""
    from util_bbdd import SyncDatabaseManager
    from util_bbdd import exceptions as e

    with tempfile.TemporaryDirectory(prefix="ubw-queries-") as tmp:
        queries_file = Path(tmp) / "queries.json"
        queries_file.write_text(json.dumps({db_type: {name: sql_template}}), encoding="utf-8")
        with SyncDatabaseManager(db_type, conn_params, queries_file=queries_file, use_pool=False) as manager:
            try:
                final_sql = str(manager.resolve_query(name, **params).final_sql)
            except (e.QueryValidationError, e.QueryParameterError, e.QueryNotFoundError) as exc:
                raise PublicError(
                    code="invalid_config", msg=Msg("integrations.sql.invalid_query_params", exc_type=type(exc).__name__)
                ) from None
            try:
                check_read_only(final_sql, db_type)
            except ReadOnlyViolation as exc:
                raise PublicError(code="not_read_only", msg=exc.msg) from None
            return _run_read_only(manager, final_sql, limit, timeout)


# --- API para el dominio -----------------------------------------------------------------------------------------


def run_free_sql(db_type: str, conn_params: dict[str, Any], sql: str, *, limit: int, timeout: float) -> TaskResult:
    return run_isolated(
        f"{__name__}:free_sql_task",
        {"db_type": db_type, "conn_params": conn_params, "sql": sql, "limit": limit, "timeout": timeout},
        timeout=timeout + 5,
    )


def run_named_query(
    db_type: str,
    conn_params: dict[str, Any],
    *,
    name: str,
    sql_template: str,
    params: dict[str, str],
    limit: int,
    timeout: float,
) -> TaskResult:
    return run_isolated(
        f"{__name__}:named_query_task",
        {
            "db_type": db_type, "conn_params": conn_params, "name": name, "sql_template": sql_template,
            "params": params, "limit": limit, "timeout": timeout,
        },
        timeout=timeout + 5,
    )  # fmt: skip
