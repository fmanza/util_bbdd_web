"""Migraciones 0018 (W-16.1) y 0019 (3.0.1): la cadena de las dos coincide con ``migrate_conn_params`` de util_bbdd.

La 0018 es la copia congelada del mapa de util_bbdd 8.0.0; la 0019 pone en ``thick`` los Oracle con
``oracle_client_path``, como hace ``migrate_conn_params`` desde 8.0.1. Las migraciones no importan util_bbdd
(ADR-006); este test sí, y compara la cadena sobre un corpus que recorre cada nombre viejo de cada motor, todas las
combinaciones de TLS de 7.x, el destino y la ruta del cliente de Oracle y los conflictos viejo + nuevo.
"""

from __future__ import annotations

import importlib.util
import itertools
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from util_bbdd.connection import migrate_conn_params
from util_bbdd.connection.migrate_params import REMOVED, RENAMED

_VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
_ABSENT = object()
#: Nota de util_bbdd 8.0.1 cuando traduce la ruta del cliente a ``thick``; la 0019 la registra en la auditoría.
CLIENT_MODE_NOTE = "ORACLE_CLIENT_MODE_EFFECTIVE"


def _load(name: str, filename: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, _VERSIONS / filename)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MIGRATION = _load("migration_0018", "0018_conn_params_util_bbdd_8.py")
CLIENT_MODE = _load("migration_0019", "0019_oracle_client_mode_efectivo.py")


def _combos(base: dict[str, Any], **choices: tuple[object, ...]) -> Iterator[dict[str, Any]]:
    names = list(choices)
    for values in itertools.product(*(choices[n] for n in names)):
        yield {**base, **{n: v for n, v in zip(names, values, strict=True) if v is not _ABSENT}}


def _corpus() -> Iterator[tuple[str, dict[str, Any]]]:
    sample: dict[str, object] = {"oracle_thick_mode": True, "sslmode": "require", "protocol": "tcps"}
    for db_type in RENAMED:
        for old, new in RENAMED[db_type].items():
            value = sample.get(old, f"v-{old}")
            yield db_type, {"host": "db", old: value}
            yield db_type, {"host": "db", old: value, new: "nuevo"}  # conflicto: gana el nuevo
        for name in REMOVED[db_type]:
            yield db_type, {"host": "db", name: "x"}
        yield db_type, {"host": "db", "user": "u"}  # sin nada que convertir
    for mode in ("allow", "", "prefer", "require", "verify-ca", "verify-full", "disable", None):
        yield "postgresql", {"sslmode": mode, "dbname": "app"}
    ca, flag = (_ABSENT, "", "ca.pem"), (_ABSENT, True, False, None, "true", "0")
    yield from (
        ("mysql", p)
        for p in _combos(
            {"host": "db"},
            ssl_ca=ca,
            ssl_cert=(_ABSENT, "c.pem"),
            ssl_key=(_ABSENT, "", "k.pem"),
            ssl_verify_cert=flag,
            ssl_verify_identity=flag,
        )
    )
    yield from (
        ("mariadb", p)
        for p in _combos(
            {"host": "db"},
            ssl=(_ABSENT, True, False, "yes"),
            ssl_ca=ca,
            ssl_cert=(_ABSENT, "c.pem"),
            ssl_verify_cert=flag,
        )
    )
    yield from (
        ("sqlserver", p)
        for p in _combos(
            {"host": "db"},
            encryption=(_ABSENT, None, "off", "optional", "Mandatory", "strict"),
            trust_cert=(_ABSENT, True, False, "1"),
            driver=(_ABSENT, "pyodbc", "pymssql"),
            sql_server_driver=(_ABSENT, "pyodbc"),
        )
    )
    target = (_ABSENT, "", "x")
    yield from (
        ("oracle", p)
        for p in _combos(
            {"host": "db"},
            dsn=target,
            service_name=target,
            sid=target,
            database=target,
            protocol=(_ABSENT, "tcp", "TCPS"),
            oracle_thick_mode=(_ABSENT, True, False, "no"),
            oracle_client_path=(_ABSENT, "", "/opt/oracle/instantclient"),
        )
    )
    yield "sqlite", {"filepath": "a.db", "database": "b.db", "timeout": 5}
    yield "desconocido", {"sslmode": "require"}


CORPUS = list(_corpus())


def test_corpus_covers_every_engine_and_old_name() -> None:
    seen = {(db_type, name) for db_type, params in CORPUS for name in params}
    expected = {(db, name) for db in RENAMED for name in [*RENAMED[db], *REMOVED[db]]}
    assert expected <= seen
    assert len(CORPUS) > 1500


def test_frozen_map_equals_util_bbdd_tables() -> None:
    assert {db: dict(names) for db, names in RENAMED.items()} == {
        db: dict(names) for db, names in MIGRATION.RENAMED.items()
    }
    assert {db: tuple(names) for db, names in REMOVED.items()} == dict(MIGRATION.REMOVED)


def test_frozen_migrations_equal_migrate_conn_params() -> None:
    """0018 y después 0019, como al actualizar desde 7.x, frente a ``migrate_conn_params`` de la util_bbdd fijada."""
    for db_type, params in CORPUS:
        ours = MIGRATION.migrate(db_type, params)
        if db_type not in RENAMED:
            assert ours.source == params
            continue
        fixed = CLIENT_MODE.effective_client_mode(db_type, ours.source)
        source = ours.source if fixed is None else fixed
        # La 0019 no está en la lista de notas de la 0018: solo añade la de la ruta del cliente, y solo cuando corrige.
        notes = (*ours.notes, *((CLIENT_MODE_NOTE,) if fixed is not None else ()))
        theirs = migrate_conn_params(db_type, params)
        assert source == theirs.params, (db_type, params)
        # El orden no cuenta: la 0018 solo los cuenta por nombre (auditoría), y 8.0.1 traduce la ruta del cliente
        # antes que el TLS de Oracle.
        assert sorted(ours.renamed) == sorted(theirs.renamed), (db_type, params)
        assert sorted(ours.dropped) == sorted(theirs.dropped), (db_type, params)
        assert sorted(notes) == sorted(note.code for note in theirs.notes), (db_type, params)


def test_corpus_has_oracle_client_paths_the_0019_fixes() -> None:
    fixed = [
        p
        for db, p in CORPUS
        if db == "oracle" and CLIENT_MODE.effective_client_mode(db, MIGRATION.migrate(db, p).source)
    ]
    assert len(fixed) > 100


def test_migration_is_idempotent() -> None:
    for db_type, params in CORPUS:
        once = MIGRATION.migrate(db_type, params).source
        assert MIGRATION.migrate(db_type, once).source == once, (db_type, params)


@pytest.mark.parametrize(
    ("db_type", "params"),
    [
        ("postgresql", {"database": "app", "tls_mode": "verify-full", "connect_timeout": 5}),
        ("mysql", {"tls_ca": "ca.pem", "tls_mode": "verify-full"}),
        ("mysql", {"tls_mode": "require"}),
        ("mariadb", {"tls_ca": "ca.pem", "tls_mode": "verify-ca"}),
        ("mariadb", {"tls_mode": "require"}),
        ("sqlserver", {"driver": "pyodbc", "tls_mode": "verify-full", "connect_timeout": 10}),
        ("sqlserver", {"tls_mode": "require", "query_timeout": 30}),
        ("sqlserver", {"tls_mode": "disable"}),
        ("oracle", {"service_name": "FREEPDB1", "tls_mode": "verify-full", "oracle_client_mode": "thick"}),
        ("sqlite", {"database": "a.db", "lock_timeout": 5}),
    ],
)
def test_downgrade_then_upgrade_restores_the_params(db_type: str, params: dict[str, Any]) -> None:
    old = MIGRATION.downgrade_params(db_type, params)

    assert old != params
    assert MIGRATION.migrate(db_type, old).source == params
