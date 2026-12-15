"""Parámetros de conexión guardados con el vocabulario de util_bbdd 8.0.0 (G77–G79; plan W-16.1, D16-3 y D16-4).

util_bbdd 8.0.0 rechaza los nombres de 7.x (``CONNECTION_PARAM_RENAMED``/``_REMOVED``): ``sslmode`` → ``tls_mode``,
``dbname`` → ``database``, ``login_timeout`` → ``connect_timeout``… Esta migración convierte ``connections.params``
(nunca lleva la contraseña: va aparte, cifrada) con una **copia congelada** de
``util_bbdd.connection.migrate_params`` 8.0.0: las migraciones no importan util_bbdd (ADR-006) y deben dar siempre el
mismo resultado. ``tests/api/test_cli_and_migrations.py`` comprueba que la copia coincide con ``migrate_conn_params``.

- TLS: se traduce el comportamiento **efectivo** de 7.2.1, no el nombre (nunca rebaja la seguridad ni la sube).
- Oracle: se queda el destino de más precedencia en 7.x (``dsn`` > ``service_name`` > ``sid`` > ``database``).
- Los retirados sin sustituto (``options`` de PostgreSQL, ``target_session_attrs``, ``pool_name``…) se descartan.

Solo se registran recuentos por motor y nombre (log y una fila de ``audit_log`` de sistema), sin valores ni nombres
de conexión. La bajada devuelve los nombres de 7.x con el mismo efecto; los descartados no vuelven.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-15
"""

from __future__ import annotations

import json
import logging
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_logger = logging.getLogger("alembic.runtime.migration")
_connections = sa.table(
    "connections",
    sa.column("id", sa.Integer()),
    sa.column("db_type", sa.String()),
    sa.column("params", sa.JSON()),
)
_audit_log = sa.table(
    "audit_log",
    sa.column("ts", sa.DateTime()),
    sa.column("actor_user_id", sa.Integer()),
    sa.column("actor_name", sa.String()),
    sa.column("action", sa.String()),
    sa.column("outcome", sa.String()),
    sa.column("target_type", sa.String()),
    sa.column("target_id", sa.String()),
    sa.column("ip", sa.String()),
    sa.column("details", sa.JSON()),
)
AUDIT_ACTION = "connection.params_migrate"

# --- Copia congelada de util_bbdd 8.0.0 (connection/migrate_params.py y los ayudantes de connection/spec.py) --------

#: Nombre viejo → nombre nuevo, por motor, en el orden en que se aplican.
RENAMED: Mapping[str, Mapping[str, str]] = {
    "postgresql": {"dbname": "database", "sslmode": "tls_mode"},
    "mysql": {
        "ssl_ca": "tls_ca",
        "ssl_cert": "tls_cert",
        "ssl_key": "tls_key",
        "ssl_verify_cert": "tls_mode",
        "ssl_verify_identity": "tls_mode",
    },
    "mariadb": {
        "ssl": "tls_mode",
        "ssl_ca": "tls_ca",
        "ssl_cert": "tls_cert",
        "ssl_key": "tls_key",
        "ssl_verify_cert": "tls_mode",
    },
    "sqlserver": {
        "login_timeout": "connect_timeout",
        "timeout": "query_timeout",
        "sql_server_driver": "driver",
        "driver_name": "odbc_driver",
        "encryption": "tls_mode",
        "trust_cert": "tls_mode",
    },
    "oracle": {
        "database": "service_name",
        "protocol": "tls_mode",
        "oracle_thick_mode": "oracle_client_mode",
        "max_lifetime": "pool_recycle",
    },
    "sqlite": {"timeout": "lock_timeout", "filepath": "database"},
    "hsqldb": {},
}

#: Parámetros retirados sin sustituto, por motor.
REMOVED: Mapping[str, tuple[str, ...]] = {
    "postgresql": (
        "options",
        "fallback_application_name",
        "tcp_keepalives_idle",
        "tcp_keepalives_interval",
        "tcp_keepalives_count",
        "target_session_attrs",
    ),
    "mysql": (),
    "mariadb": ("pool_name",),
    "sqlserver": ("as_dict",),
    "oracle": ("encoding",),
    "sqlite": ("check_same_thread", "cached_statements", "pool_size"),
    "hsqldb": (),
}

_ORACLE_TARGETS = ("dsn", "service_name", "sid", "database")
_TRUE = frozenset({"1", "true", "yes", "y", "on"})
_FALSE = frozenset({"0", "false", "no", "n", "off", ""})


def _has_value(value: object) -> bool:
    return value is not None and not (isinstance(value, str) and value.strip() == "")


def _parse_bool(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value != 0
    if isinstance(value, str) and value.strip().lower() in _TRUE | _FALSE:
        return value.strip().lower() in _TRUE
    return None


def _flag(value: Any) -> bool | None:
    return None if value is None else _parse_bool(value)


class _Migration:
    """Estado de una conversión: copia de la entrada, renombrados, descartes y códigos de las notas."""

    def __init__(self, db_type: str, params: Mapping[str, Any]) -> None:
        self.db_type = db_type
        self.source: dict[str, Any] = dict(params)
        self.renamed: list[tuple[str, str]] = []
        self.dropped: list[str] = []
        self.notes: list[str] = []

    def old(self, name: str) -> Any:
        return self.source.get(name)

    def present(self, *names: str) -> bool:
        return any(name in self.source for name in names)

    def drop(self, name: str) -> None:
        if name in self.source:
            del self.source[name]
            self.dropped.append(name)

    def rename(self, old: str, new: str, value: Any) -> None:
        del self.source[old]
        if new in self.source and (old, new) not in self.renamed and not any(n == new for _, n in self.renamed):
            self.dropped.append(old)
            self.notes.append("CONNECTION_PARAM_CONFLICT")
            return
        self.source[new] = value
        self.renamed.append((old, new))

    def rename_group(self, olds: tuple[str, ...], new: str, value: Any) -> None:
        if value is None:
            for old in olds:
                self.drop(old)
            return
        if new in self.source and not any(n == new for _, n in self.renamed):
            for old in olds:
                self.drop(old)
                self.notes.append("CONNECTION_PARAM_CONFLICT")
            return
        for old in olds:
            del self.source[old]
            self.renamed.append((old, new))
        self.source[new] = value


def _tls_postgresql(m: _Migration) -> None:
    if m.present("sslmode"):
        mode = str(m.old("sslmode") or "prefer").strip().lower()
        m.rename_group(("sslmode",), "tls_mode", "prefer" if mode in {"allow", ""} else mode)


def _tls_mysql(m: _Migration) -> None:
    if not m.present("ssl_ca", "ssl_cert", "ssl_key", "ssl_verify_cert", "ssl_verify_identity"):
        return
    ca, cert, key = (_has_value(m.old(n)) for n in ("ssl_ca", "ssl_cert", "ssl_key"))
    verify_cert, verify_identity = _flag(m.old("ssl_verify_cert")), _flag(m.old("ssl_verify_identity"))
    mode: str | None
    if ca:
        mode = "require" if verify_cert is False else "verify-ca" if verify_identity is False else "verify-full"
    elif verify_cert:
        mode = "verify-ca"
    elif cert or key or verify_cert is not None or verify_identity is not None:
        mode = "require"
    else:
        mode = None
    for old, new in (("ssl_ca", "tls_ca"), ("ssl_cert", "tls_cert"), ("ssl_key", "tls_key")):
        if m.present(old):
            m.rename(old, new, m.old(old))
    flags = tuple(n for n in ("ssl_verify_cert", "ssl_verify_identity") if m.present(n))
    if flags:
        m.rename_group(flags, "tls_mode", mode)
    elif mode is not None and "tls_mode" not in m.source:
        m.source["tls_mode"] = mode


def _tls_mariadb(m: _Migration) -> None:
    if not m.present("ssl", "ssl_ca", "ssl_cert", "ssl_key", "ssl_verify_cert"):
        return
    ca = _has_value(m.old("ssl_ca"))
    files = ca or _has_value(m.old("ssl_cert")) or _has_value(m.old("ssl_key"))
    verify_cert = _flag(m.old("ssl_verify_cert"))
    if not (_flag(m.old("ssl")) or files or verify_cert is not None):
        mode = "disable"
    elif verify_cert is True or (verify_cert is None and ca):
        mode = "verify-ca"
    else:
        mode = "require"
    for old, new in (("ssl_ca", "tls_ca"), ("ssl_cert", "tls_cert"), ("ssl_key", "tls_key")):
        if m.present(old):
            m.rename(old, new, m.old(old))
    flags = tuple(n for n in ("ssl", "ssl_verify_cert") if m.present(n))
    if flags:
        m.rename_group(flags, "tls_mode", mode)
    elif "tls_mode" not in m.source:
        m.source["tls_mode"] = mode


def _tls_sqlserver(m: _Migration) -> None:
    olds = tuple(n for n in ("encryption", "trust_cert") if m.present(n))
    if not olds:
        return
    encryption = str(m.old("encryption") or "optional").strip().lower()
    trust = bool(_flag(m.old("trust_cert")))
    driver = str(m.old("driver") or m.old("sql_server_driver") or "pymssql").strip().lower()
    if encryption == "off":
        mode = "disable"
    elif encryption != "mandatory":
        mode = "prefer"
    elif trust:
        mode = "require"
    elif driver == "pyodbc":
        mode = "verify-full"
    else:
        mode = "require"
        m.notes.append("TLS_VALIDATION_DRIVER_DEFINED")
    m.rename_group(olds, "tls_mode", mode)


def _tls_oracle(m: _Migration) -> None:
    if m.present("protocol"):
        tcps = str(m.old("protocol") or "tcp").strip().lower() == "tcps"
        m.rename_group(("protocol",), "tls_mode", "verify-full" if tcps else "disable")


def _oracle_target(m: _Migration) -> None:
    chosen = next((n for n in _ORACLE_TARGETS if _has_value(m.old(n))), None)
    for name in _ORACLE_TARGETS:
        if name in m.source and name != chosen:
            m.drop(name)
            m.notes.append("CONNECTION_PARAM_SUPERSEDED")
    if chosen == "database":
        m.rename("database", "service_name", m.old("database"))


_TLS: Mapping[str, Callable[[_Migration], None]] = {
    "postgresql": _tls_postgresql,
    "mysql": _tls_mysql,
    "mariadb": _tls_mariadb,
    "sqlserver": _tls_sqlserver,
    "oracle": _tls_oracle,
}
_VALUE: Mapping[str, Callable[[Any], Any]] = {"oracle_thick_mode": lambda value: "thick" if _flag(value) else "thin"}


def migrate(db_type: str, params: Mapping[str, Any]) -> _Migration:
    """``migrate_conn_params`` de util_bbdd 8.0.0 (un motor desconocido no cambia: util_bbdd lo rechazaría)."""
    m = _Migration(db_type, params)
    if db_type not in RENAMED:
        return m
    if db_type == "oracle":
        _oracle_target(m)
    tls = _TLS.get(db_type)
    for old, new in RENAMED[db_type].items():
        if not m.present(old):
            continue
        if new in {"tls_mode", "tls_ca", "tls_cert", "tls_key"} and tls is not None:
            tls(m)
            tls = None
            continue
        if new.startswith("tls_"):
            continue
        convert = _VALUE.get(old)
        m.rename(old, new, convert(m.old(old)) if convert else m.old(old))
    for name in REMOVED[db_type]:
        m.drop(name)
    return m


# --- Bajada: nombres de 7.x con el mismo efecto ------------------------------------------------------------------

_DOWN_RENAMED: Mapping[str, Mapping[str, str]] = {
    "postgresql": {},  # ``database`` ya existía en 7.x: se deja
    "mysql": {"tls_ca": "ssl_ca", "tls_cert": "ssl_cert", "tls_key": "ssl_key"},
    "mariadb": {"tls_ca": "ssl_ca", "tls_cert": "ssl_cert", "tls_key": "ssl_key"},
    "sqlserver": {
        "connect_timeout": "login_timeout",
        "query_timeout": "timeout",
        "driver": "sql_server_driver",
        "odbc_driver": "driver_name",
    },
    "oracle": {"pool_recycle": "max_lifetime"},
    "sqlite": {"lock_timeout": "timeout"},
}


def _tls_down(db_type: str, mode: object) -> dict[str, object]:
    mode = str(mode)
    match db_type:
        case "postgresql":
            return {"sslmode": mode}
        case "oracle":
            return {"protocol": "tcps" if mode != "disable" else "tcp"}
        case "sqlserver":
            return {
                "disable": {"encryption": "off"},
                "prefer": {"encryption": "optional"},
                "require": {"encryption": "mandatory", "trust_cert": True},
            }.get(mode, {"encryption": "mandatory"})
        case "mysql":
            return {
                "require": {"ssl_verify_cert": False},
                "verify-ca": {"ssl_verify_cert": True, "ssl_verify_identity": False},
                "verify-full": {"ssl_verify_cert": True, "ssl_verify_identity": True},
            }.get(mode, {})
        case "mariadb":
            return {"require": {"ssl": True, "ssl_verify_cert": False}, "verify-ca": {"ssl": True}}.get(mode, {})
    return {}


def downgrade_params(db_type: str, params: Mapping[str, Any]) -> dict[str, Any]:
    """Nombres de 7.x para ``params`` de 8.0.0 (los descartados al subir no vuelven)."""
    result: dict[str, Any] = {}
    for name, value in params.items():
        if name == "tls_mode":
            result.update(_tls_down(db_type, value))
        elif db_type == "oracle" and name == "oracle_client_mode":
            result["oracle_thick_mode"] = value == "thick"
        else:
            result[_DOWN_RENAMED.get(db_type, {}).get(name, name)] = value
    return result


# --- Migración -----------------------------------------------------------------------------------------------------


def _rows(bind: sa.Connection) -> list[tuple[int, str, dict[str, Any]]]:
    rows = bind.execute(sa.select(_connections.c.id, _connections.c.db_type, _connections.c.params)).all()
    result = []
    for connection_id, db_type, params in rows:
        if isinstance(params, str):
            params = json.loads(params)
        if isinstance(params, dict):
            result.append((connection_id, str(db_type), params))
    return result


def upgrade() -> None:
    bind = op.get_bind()
    changed: Counter[str] = Counter()
    renamed: Counter[str] = Counter()
    dropped: Counter[str] = Counter()
    notes: Counter[str] = Counter()
    for connection_id, db_type, params in _rows(bind):
        m = migrate(db_type, params)
        if m.source == params:
            continue
        bind.execute(sa.update(_connections).where(_connections.c.id == connection_id).values(params=m.source))
        changed[db_type] += 1
        renamed.update(f"{db_type}.{old}" for old, _ in m.renamed)
        dropped.update(f"{db_type}.{name}" for name in m.dropped)
        notes.update(f"{db_type}.{code}" for code in m.notes)
    total = sum(changed.values())
    _logger.info(
        "Conexiones convertidas a util_bbdd 8.0.0: %d",
        total,
        extra={"by_engine": dict(changed), "renamed": dict(renamed), "dropped": dict(dropped), "notes": dict(notes)},
    )
    if total:
        bind.execute(
            sa.insert(_audit_log).values(
                ts=datetime.now(UTC).replace(tzinfo=None),  # como UTCDateTime: UTC sin zona
                actor_user_id=None,
                actor_name="system",
                action=AUDIT_ACTION,
                outcome="success",
                target_type="connection",
                target_id=None,
                ip=None,
                details={
                    "util_bbdd": "8.0.0",
                    "connections": dict(sorted(changed.items())),
                    "renamed": dict(sorted(renamed.items())),
                    "dropped": dict(sorted(dropped.items())),
                    "notes": dict(sorted(notes.items())),
                },
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    for connection_id, db_type, params in _rows(bind):
        old = downgrade_params(db_type, params)
        if old != params:
            bind.execute(sa.update(_connections).where(_connections.c.id == connection_id).values(params=old))
