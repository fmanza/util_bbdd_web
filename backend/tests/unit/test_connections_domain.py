"""Reglas puras de conexiones: cifrado, allowlist, hosts de destino, validación de parámetros y catálogo."""

from __future__ import annotations

import ipaddress
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings
from app.domain.connections.allowlist import (
    IPAddress,
    build_policy,
    is_allowed,
    normalize_pattern,
    target_hosts,
)
from app.domain.connections.crypto import SecretBox, SecretDecryptError, parse_keys
from app.domain.connections.errors import ConnectionParamsError, InvalidAllowlistPatternError
from app.domain.connections.params import resolve_paths, validate_params, with_timeouts
from app.integrations.util_bbdd.catalog import (
    InvalidParamsError,
    build_params,
    engine_detail,
    list_engines,
    migration_engines,
)
from app.integrations.util_bbdd.oracle_dsn import UnsupportedDsnError

# --- cifrado -----------------------------------------------------------------------------------------------------


def test_secret_box_roundtrip_hides_plaintext() -> None:
    box = SecretBox([Fernet.generate_key().decode()])

    token = box.encrypt({"password": "muy-secreta"})

    assert "muy-secreta" not in token
    assert box.decrypt(token) == {"password": "muy-secreta"}


def test_rotation_reencrypts_with_primary_key() -> None:
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    token = SecretBox([old]).encrypt({"password": "x"})

    rotated = SecretBox(parse_keys(f"{new}, {old}")).rotate(token)

    assert SecretBox([new]).decrypt(rotated) == {"password": "x"}
    with pytest.raises(SecretDecryptError):
        SecretBox([new]).decrypt(token)


# --- allowlist ---------------------------------------------------------------------------------------------------


def _resolver(mapping: dict[str, list[str]]):  # type: ignore[no-untyped-def]
    def resolve(host: str) -> list[IPAddress]:
        if host not in mapping:
            raise OSError("no resuelve")
        return [ipaddress.ip_address(ip) for ip in mapping[host]]

    return resolve


DNS = _resolver(
    {
        "db.corp.local": ["10.1.2.3"],
        "corp.local": ["10.1.0.1"],
        "public.example": ["93.184.216.34"],
        "localhost": ["127.0.0.1"],
        "metadata": ["169.254.169.254"],
        "mixed.corp.local": ["10.1.2.4", "93.184.216.35"],
        "10.9.9.9": ["10.9.9.9"],
        "mapped": ["::ffff:169.254.169.254"],
    }
)


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [("10.0.0.0/8", "10.0.0.0/8"), ("10.1.2.3", "10.1.2.3/32"), ("DB.Corp.Local", "db.corp.local"), ("*", "*")],
)
def test_normalize_pattern(raw: str, normalized: str) -> None:
    assert normalize_pattern(raw) == normalized


@pytest.mark.parametrize("raw", ["", "http://x", "a b", "*.*.x", "-bad.example"])
def test_invalid_patterns_rejected(raw: str) -> None:
    with pytest.raises(InvalidAllowlistPatternError):
        normalize_pattern(raw)


def test_empty_allowlist_denies_everything() -> None:
    assert not is_allowed("db.corp.local", build_policy([]), DNS)


@pytest.mark.parametrize(
    ("patterns", "host", "allowed"),
    [
        (["10.0.0.0/8"], "db.corp.local", True),
        (["db.corp.local"], "db.corp.local", True),
        (["*.corp.local"], "db.corp.local", True),
        (["*.corp.local"], "corp.local", False),
        (["*"], "public.example", True),
        (["10.0.0.0/8"], "public.example", False),
        (["10.0.0.0/8"], "mixed.corp.local", False),
        (["10.0.0.0/8"], "10.9.9.9", True),
        (["*"], "localhost", False),
        (["127.0.0.1/32"], "localhost", True),
        (["*", "169.254.0.0/16"], "metadata", False),
        (["*"], "mapped", False),
        (["*"], "no-resuelve.example", False),
    ],
)
def test_allowlist_policy(patterns: list[str], host: str, allowed: bool) -> None:
    assert is_allowed(host, build_policy(patterns), DNS) is allowed


@pytest.mark.parametrize(
    ("db_type", "params", "hosts"),
    [
        ("postgresql", {"host": "db1"}, ["db1"]),
        ("oracle", {"dsn": "ora.corp:1521/FREEPDB1"}, ["ora.corp"]),
        ("oracle", {"dsn": "tcps://ora.corp:2484/svc"}, ["ora.corp"]),
        ("oracle", {"dsn": "(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(HOST=a.corp)(PORT=1521)))"}, ["a.corp"]),
        ("oracle", {"dsn": "a.corp:1521,b.corp:1522/s"}, ["a.corp", "b.corp"]),
        ("oracle", {"dsn": "a.corp:1521;b.corp:1522/s"}, ["a.corp", "b.corp"]),
        ("oracle", {"dsn": "a.corp,b.corp:1521/s"}, ["a.corp", "b.corp"]),
        ("oracle", {"dsn": "[::1]:1521/s"}, ["::1"]),
        (
            "oracle",
            {
                "dsn": "(DESCRIPTION=(ADDRESS_LIST=(ADDRESS=(PROTOCOL=TCP)(HOST=a.corp)(PORT=1521))"
                '(ADDRESS=(PROTOCOL=TCPS)(HOST="b.corp")(PORT=2484)))(CONNECT_DATA=(SID=x)))'
            },
            ["a.corp", "b.corp"],
        ),
        ("oracle", {"host": "ora2", "service_name": "x"}, ["ora2"]),
        ("hsqldb", {"jdbc_url": "jdbc:hsqldb:hsql://hs.corp:9001/db"}, ["hs.corp"]),
        ("hsqldb", {"jdbc_url": "jdbc:hsqldb:mem:test"}, []),
        ("sqlite", {"database": "/x.db", "host": "ignorado"}, []),
    ],
)
def test_target_hosts(db_type: str, params: dict[str, str], hosts: list[str]) -> None:
    assert target_hosts(db_type, params) == hosts


UNSUPPORTED_DSN = [
    "a.corp/s?https_proxy=p.corp&https_proxy_port=80",
    "(DESCRIPTION=(ADDRESS=(PROTOCOL=TCPS)(HOST=a.corp)(PORT=1)(HTTPS_PROXY=p.corp)(HTTPS_PROXY_PORT=80))"
    "(CONNECT_DATA=(SID=x)))",
    "(DESCRIPTION=(ADDRESS=(PROTOCOL=IPC)(KEY=x)))",
    "(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP)(PORT=1521)))",
    "ldap://a.corp/x",
    "config-file:///etc/x.json",
    "Config-File:///etc/x.json",
    "alias_que_no_existe",
]


@pytest.mark.parametrize("dsn", UNSUPPORTED_DSN)
def test_oracle_dsn_that_cannot_be_checked_is_rejected(dsn: str, files_settings: Settings) -> None:
    with pytest.raises(UnsupportedDsnError):
        target_hosts("oracle", {"dsn": dsn})
    with pytest.raises(ConnectionParamsError) as error:
        validate_params(engine_detail("oracle"), {"dsn": dsn}, files_settings)
    assert error.value.detail is not None and error.value.detail.key == "connections.oracle_dsn"


# --- parámetros --------------------------------------------------------------------------------------------------


@pytest.fixture
def files_settings(tmp_path: Path) -> Settings:
    (tmp_path / "files").mkdir()
    return Settings(files_dir=tmp_path / "files", environment="production")


@pytest.mark.parametrize(
    ("db_type", "params", "fragment"),
    [
        ("postgresql", {"nope": 1}, "no es un parámetro"),
        ("postgresql", {"password": "x"}, "campo «password»"),
        ("mariadb", {"init_command": "SET x=1"}, "por seguridad"),
        ("mariadb", {"encoding_errors": "replace"}, "no es un parámetro"),  # retirado en util_bbdd 5.0.0 (W-8.1)
        ("postgresql", {"port": "5432"}, "integer"),
        ("postgresql", {"port": True}, "integer"),
        ("postgresql", {"tls_mode": "siempre"}, "debe ser uno de"),
        ("sqlite", {"database": "../config.db"}, "UBW_FILES_DIR"),
        ("sqlite", {"database": "/etc/passwd"}, "UBW_FILES_DIR"),
        ("sqlite", {"database": ":memory:"}, "memoria"),
        ("mysql", {"tls_key": "../../secrets/app_secret_key.txt"}, "UBW_FILES_DIR"),
        ("hsqldb", {"jdbc_url": "jdbc:hsqldb:res:/x"}, "jdbc_url"),
        ("hsqldb", {"jdbc_url": "jdbc:hsqldb:hsql://hs/db;user=SA;PASSWORD=x"}, "contraseña"),
        ("hsqldb", {"jdbc_url": "jdbc:hsqldb:file:dbs/x;password=x"}, "contraseña"),
        ("hsqldb", {"jdbc_url": "jdbc:hsqldb:file:../../data/x"}, "UBW_FILES_DIR"),
    ],
)
def test_invalid_params_rejected(
    files_settings: Settings, db_type: str, params: dict[str, object], fragment: str
) -> None:
    with pytest.raises(ConnectionParamsError) as info:
        validate_params(engine_detail(db_type), params, files_settings)

    assert info.value.detail is not None and fragment in info.value.detail.render("es")


def test_valid_params_are_normalized(files_settings: Settings) -> None:
    files = files_settings.files_dir

    pg = validate_params(
        engine_detail("postgresql"), {"host": "db", "port": 5433, "tls_mode": "require", "schema": ""}, files_settings
    )
    lite = validate_params(engine_detail("sqlite"), {"database": str(files / "sub" / "a.db")}, files_settings)
    hs = validate_params(engine_detail("hsqldb"), {"jdbc_url": "jdbc:hsqldb:file:dbs/x;shutdown=true"}, files_settings)

    assert pg == {"host": "db", "port": 5433, "tls_mode": "require"}
    assert lite == {"database": "sub/a.db"}
    assert hs == {"jdbc_url": "jdbc:hsqldb:file:dbs/x;shutdown=true"}
    assert resolve_paths(engine_detail("sqlite"), lite, files_settings) == {
        "database": str(files.resolve() / "sub/a.db")
    }


def test_connect_timeouts_injected_only_when_missing() -> None:
    assert with_timeouts("sqlserver", {"host": "x"})["connect_timeout"] == 10
    assert with_timeouts("postgresql", {"connect_timeout": 3})["connect_timeout"] == 3
    assert "connect_timeout" not in with_timeouts("sqlite", {})


# --- catálogo (capa anticorrupción) ------------------------------------------------------------------------------


def test_catalog_lists_all_util_bbdd_engines() -> None:
    engines = {e.db_type: e for e in list_engines()}

    assert set(engines) == {"mariadb", "mysql", "oracle", "postgresql", "hsqldb", "sqlserver", "sqlite"}
    assert engines["postgresql"].default_port == 5432
    assert engines["sqlite"].default_port is None
    assert engines["hsqldb"].capabilities.async_supported is False
    assert engines["sqlserver"].driver_package == "pymssql"  # default_driver también en SQL Server (G14)
    assert "cx_Oracle" not in {d.name for d in engines["oracle"].drivers}  # G8
    # G5: sin SQLAlchemy, HSQLDB no compara, ni vuelca ni carga; SQLite gestiona sus claves foráneas en el volcado (11.0.0).
    hsqldb, sqlite = engines["hsqldb"].capabilities, engines["sqlite"].capabilities
    assert (hsqldb.documentation, hsqldb.compare, hsqldb.dump, hsqldb.bulk) == (True, False, False, False)
    assert (sqlite.dump, sqlite.dump_constraints, sqlite.migrate_source) == (True, True, False)
    assert next(d for d in engines["sqlite"].drivers if d.name == "sqlite3").installed


def test_param_kinds_come_from_util_bbdd() -> None:
    """Contrato G12/G78: el catálogo de la web es el ``get_connection_spec`` de util_bbdd, con todas sus clases
    conocidas por la web; una clase desconocida se trata como ``blocked`` (falla cerrado)."""
    from typing import get_args

    from util_bbdd.connection import get_connection_spec

    from app.integrations.util_bbdd.catalog import ParamKind, _kind

    for engine in list_engines():
        spec = get_connection_spec(engine.db_type)
        assert [p.name for p in engine.params] == [p.name for p in spec.params], engine.db_type
        assert {p.kind for p in spec.params} <= set(get_args(ParamKind)), engine.db_type
    kinds = {(e.db_type, p.name): p.kind for e in list_engines() for p in e.params}
    expected = {("oracle", "dsn"): "host", ("hsqldb", "jdbc_url"): "host", ("mariadb", "init_command"): "blocked",
                ("postgresql", "port"): "port", ("mysql", "tls_ca"): "path", ("postgresql", "tls_mode"): "plain",
                ("postgresql", "password"): "secret", ("sqlite", "database"): "path"}  # fmt: skip
    assert {key: kinds[key] for key in expected} == expected
    assert _kind("inventado") == "blocked"


def test_util_bbdd_8_1_parameters_reach_the_catalog() -> None:
    """util_bbdd 8.1.0: ``query_timeout``/``lock_timeout`` en MySQL y MariaDB (grupo de tiempos) y ``tls_ca`` de Oracle
    (ruta de la carpeta de ficheros) con su regla de modo thin."""
    for db_type in ("mysql", "mariadb"):
        params = {p.name: p for p in engine_detail(db_type).params}
        assert {(params[n].group, params[n].kind) for n in ("query_timeout", "lock_timeout")} == {("timeouts", "plain")}
    oracle = engine_detail("oracle")
    tls_ca = {p.name: p for p in oracle.params}["tls_ca"]
    assert (tls_ca.group, tls_ca.kind) == ("tls", "path")
    assert any(r.kind == "applies_when" and r.params == ("tls_ca",) for r in oracle.rules)


def test_odbc_driver_has_no_default_because_it_is_resolved_at_connect() -> None:
    """GAPS G83 (resuelto en util_bbdd 9.0.1): sin indicarlo se usa el driver ODBC más reciente instalado, así que el
    catálogo no publica «ODBC Driver 17 for SQL Server» (la constante de respaldo) como valor por defecto."""
    odbc_driver = {p.name: p for p in engine_detail("sqlserver").params}["odbc_driver"]

    assert odbc_driver.default is None
    # El resto de valores por defecto se publican tal cual.
    assert {p.name: p for p in engine_detail("sqlserver").params}["tls_mode"].default == "prefer"


def test_param_types_are_mapped_to_the_web_vocabulary() -> None:
    params = {p.name: p for p in engine_detail("postgresql").params}

    options = params["tls_mode"].options or ()
    assert (params["port"].type, params["tls_mode"].type) == ("integer", "string")
    assert [o.value for o in options] == ["disable", "prefer", "require", "verify-ca", "verify-full"]
    assert options[0].label == "Sin cifrado"
    assert {p.type for e in list_engines() for p in e.params} <= {"string", "integer", "float", "boolean", "object"}


def test_migration_engines_come_from_util_bbdd_and_match_the_form() -> None:
    from typing import get_args

    from app.domain.runs.operations import MigrationEngine

    sources, targets = migration_engines()

    assert {"oracle", "postgresql"} <= sources and "sqlite" not in sources
    assert set(get_args(MigrationEngine)) == targets, "El Literal del formulario debe ofrecer los destinos de util_bbdd"
    assert engine_detail("oracle").capabilities.migrate_source
    assert not engine_detail("sqlite").capabilities.migrate_target


def test_build_params_reports_missing_required_without_secrets() -> None:
    with pytest.raises(InvalidParamsError) as info:
        build_params("postgresql", {"host": "db", "password": "no-mostrar"})

    text = info.value.msg.render("es")
    assert "user" in text
    assert "no-mostrar" not in text
    assert (
        build_params("postgresql", {"host": "h", "user": "u", "password": "p", "database": "d", "tls_mode": "require"})[
            "tls_mode"
        ]
        == "require"
    )


def test_capabilities_mirror_util_bbdd() -> None:
    """Contrato G5: cada capacidad de la web existe en ``get_engine_capabilities`` (si util_bbdd renombra una, falla
    aquí en lugar de quedarse en ``False``) y coincide con ella en todos los motores."""
    import dataclasses

    from util_bbdd.connection import get_engine_capabilities

    from app.integrations.util_bbdd.catalog import EngineCapabilities

    ours = {f.name for f in dataclasses.fields(EngineCapabilities)}
    for engine in list_engines():
        theirs = dataclasses.asdict(get_engine_capabilities(engine.db_type))  # type: ignore[arg-type]
        assert ours <= set(theirs), sorted(ours - set(theirs))
        assert dataclasses.asdict(engine.capabilities) == {name: theirs[name] for name in ours}


def test_probe_takes_the_version_from_util_bbdd() -> None:
    """G43 (util_bbdd 5.0.0, W-8.3): la versión es la numérica de ``get_server_version_info()``; si el servidor no da
    números (o ``None``), el texto de ``get_server_version()``, recortado. Sin SQLAlchemy y sin romper la prueba."""
    from unittest.mock import MagicMock

    from app.integrations.util_bbdd.probe import MAX_SERVER_VERSION, _server_version

    numeric = MagicMock()
    numeric.get_server_version_info.return_value = (23, 26, 3, 0, 0)
    text_only = MagicMock()
    text_only.get_server_version_info.return_value = None
    text_only.get_server_version.return_value = "HSQL " + "x" * 300
    missing = MagicMock()
    missing.get_server_version_info.return_value = None
    missing.get_server_version.return_value = None
    broken = MagicMock()
    broken.get_server_version_info.side_effect = RuntimeError

    assert _server_version(numeric) == "23.26.3.0.0"
    numeric.get_server_version.assert_not_called()
    numeric.get_sqlalchemy_engine.assert_not_called()
    assert _server_version(text_only) == ("HSQL " + "x" * 300)[:MAX_SERVER_VERSION]
    assert _server_version(missing) is None
    assert _server_version(broken) is None


def test_probe_task_pings_sqlite(tmp_path: Path) -> None:
    import sqlite3

    from app.integrations.util_bbdd.probe import test_task

    database = tmp_path / "x.db"
    sqlite3.connect(database).close()

    assert test_task("sqlite", build_params("sqlite", {"database": str(database)}))["server_version"]


def test_a_repeated_host_in_an_oracle_dsn_is_rejected() -> None:
    from app.integrations.util_bbdd.oracle_dsn import UnsupportedDsnError, oracle_dsn_hosts

    address = "(DESCRIPTION=(ADDRESS=(PROTOCOL=TCP){hosts}(PORT=1521))(CONNECT_DATA=(SERVICE_NAME=s)))"
    assert oracle_dsn_hosts(address.format(hosts="(HOST=a)")) == ["a"]
    with pytest.raises(UnsupportedDsnError):
        oracle_dsn_hosts(address.format(hosts="(HOST=a)(HOST=b)"))


@pytest.mark.parametrize("host", ["a" * 64 + ".example.test", "a..example.test"])
def test_a_host_name_with_an_invalid_label_does_not_resolve(host: str) -> None:
    from app.domain.connections import allowlist

    with pytest.raises(OSError):
        allowlist.resolve(host)
