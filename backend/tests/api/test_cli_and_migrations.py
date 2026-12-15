from __future__ import annotations

import io

import pytest
from sqlalchemy import inspect

from app.cli import main
from app.core.config import Settings
from app.db.session import get_engine
from tests.conftest import run_migrations


def test_create_admin_from_stdin(
    migrated: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("frase-de-paso-admin\n"))

    code = main(["create-admin", "--username", "Jefa", "--password-stdin"])

    assert code == 0
    out = capsys.readouterr()
    assert "jefa" in out.out
    assert "frase-de-paso-admin" not in out.out + out.err


def test_create_admin_rejects_duplicate_and_weak_password(
    migrated: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("frase-de-paso-admin\n"))
    main(["create-admin", "--username", "jefa", "--password-stdin"])
    monkeypatch.setattr("sys.stdin", io.StringIO("frase-de-paso-admin\n"))
    assert main(["create-admin", "--username", "jefa", "--password-stdin"]) == 1

    monkeypatch.setattr("sys.stdin", io.StringIO("corta\n"))
    assert main(["create-admin", "--username", "otra", "--password-stdin"]) == 1
    assert "al menos" in capsys.readouterr().err


def test_migration_upgrade_downgrade_upgrade(settings: Settings) -> None:
    from alembic import command
    from alembic.config import Config

    from tests.conftest import BACKEND_DIR

    run_migrations()
    assert {"users", "sessions", "audit_log"} <= set(inspect(get_engine()).get_table_names())

    command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), "0001")
    assert "users" not in inspect(get_engine()).get_table_names()

    run_migrations()
    assert "users" in inspect(get_engine()).get_table_names()


def test_migration_0011_drops_encoding_errors_from_mariadb(settings: Settings) -> None:
    """W-8.1: util_bbdd 5.0.0 retira ``encoding_errors``; la 0011 lo quita de las conexiones MariaDB guardadas y no
    toca el resto de claves ni de motores. El ``downgrade`` no cambia nada."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from tests.conftest import BACKEND_DIR

    run_migrations("0010")
    engine = get_engine()
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, username, display_name, password_hash, role, is_active, failed_attempts, "
                "password_changed_at, created_at, updated_at) "
                "VALUES (1, 'jefa', 'Jefa', 'x', 'admin', 1, 0, '2026-10-29', '2026-10-29', '2026-10-29')"
            )
        )
        for connection_id, db_type, params in (
            (1, "mariadb", '{"host": "db", "encoding_errors": "replace", "charset": "utf8mb4"}'),
            (2, "mariadb", '{"host": "db2"}'),
            (3, "mysql", '{"host": "db3", "charset": "utf8mb4"}'),
        ):
            connection.execute(
                text(
                    "INSERT INTO connections (id, owner_id, name, db_type, description, params, visibility, read_only, "
                    "created_at, updated_at) VALUES (:id, 1, :name, :db_type, '', :params, 'private', 1, "
                    "'2026-10-29', '2026-10-29')"
                ),
                {"id": connection_id, "name": f"c{connection_id}", "db_type": db_type, "params": params},
            )

    def stored() -> dict[int, dict[str, object]]:
        import json

        with engine.connect() as connection:
            rows = connection.execute(text("SELECT id, params FROM connections ORDER BY id")).all()
        return {row[0]: json.loads(row[1]) for row in rows}

    after = {
        1: {"host": "db", "charset": "utf8mb4"},
        2: {"host": "db2"},
        3: {"host": "db3", "charset": "utf8mb4"},
    }
    run_migrations()
    assert stored() == after

    command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), "0010")
    assert stored() == after

    run_migrations()
    assert stored() == after


def _seed_related_rows() -> None:
    """Un usuario con una fila en cada tabla que depende de ``users`` desde la 0004 (``ON DELETE CASCADE`` o
    ``SET NULL``). Solo usa columnas que existen desde entonces."""
    from sqlalchemy import text

    with get_engine().begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, username, display_name, password_hash, role, is_active, failed_attempts, "
                "password_changed_at, created_at, updated_at) "
                "VALUES (1, 'jefa', 'Jefa', 'x', 'admin', 1, 0, '2026-11-23', '2026-11-23', '2026-11-23')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO sessions (id, token_hash, user_id, created_at, last_seen_at, expires_at) "
                "VALUES (1, 'h', 1, '2026-11-23', '2026-11-23', '2026-11-24')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO audit_log (id, ts, actor_user_id, action, outcome) VALUES (1, '2026-11-23', 1, 'x', 'ok')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO connections (id, owner_id, name, db_type, description, params, visibility, read_only, "
                "created_at, updated_at) VALUES (1, 1, 'c', 'sqlite', '', '{}', 'private', 1, '2026-11-23', "
                "'2026-11-23')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO projects (id, owner_id, name, description, created_at, updated_at) "
                "VALUES (1, 1, 'p', '', '2026-11-23', '2026-11-23')"
            )
        )


#: Lo que devuelve ``_related_rows()`` si nada se ha borrado ni ha perdido su usuario.
RELATED_INTACT = ([1], [1], [1], [1])


def _related_rows() -> tuple[object, ...]:
    from sqlalchemy import text

    with get_engine().connect() as connection:
        return (
            connection.execute(text("SELECT user_id FROM sessions")).scalars().all(),
            connection.execute(text("SELECT actor_user_id FROM audit_log")).scalars().all(),
            connection.execute(text("SELECT owner_id FROM connections")).scalars().all(),
            connection.execute(text("SELECT owner_id FROM projects")).scalars().all(),
        )


def test_migration_0012_preserves_related_rows(settings: Settings) -> None:
    """La 0012 añade ``users.color_scheme`` sin recrear ``users``: con ``foreign_keys=ON``, un ``DROP TABLE users``
    (modo batch) borraría en cascada sesiones, conexiones y proyectos y dejaría la auditoría sin autor."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    from tests.conftest import BACKEND_DIR

    run_migrations("0011")
    _seed_related_rows()
    engine = get_engine()

    run_migrations()
    assert _related_rows() == RELATED_INTACT
    with engine.connect() as connection:
        assert connection.execute(text("SELECT color_scheme FROM users")).scalar_one() == "auto"
    with pytest.raises(IntegrityError, match="ck_users_color_scheme"), engine.begin() as connection:
        connection.execute(text("UPDATE users SET color_scheme = 'sepia'"))

    command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), "0011")
    assert "color_scheme" not in {column["name"] for column in inspect(engine).get_columns("users")}
    assert _related_rows() == RELATED_INTACT

    run_migrations()
    assert _related_rows() == RELATED_INTACT


def test_migration_0013_backfills_actor_name(settings: Settings) -> None:
    """La 0013 añade ``audit_log.actor_name`` con el nombre de cada actor, sin recrear tablas, y su ``downgrade`` la
    quita sin tocar el resto."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from tests.conftest import BACKEND_DIR

    run_migrations("0012")
    _seed_related_rows()
    engine = get_engine()

    run_migrations()
    assert _related_rows() == RELATED_INTACT
    with engine.connect() as connection:
        assert connection.execute(text("SELECT actor_name FROM audit_log")).scalar_one() == "jefa"

    command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), "0012")
    assert "actor_name" not in {column["name"] for column in inspect(engine).get_columns("audit_log")}
    assert _related_rows() == RELATED_INTACT


def test_downgrade_to_0004_and_0003_preserves_related_rows(settings: Settings) -> None:
    """Los ``downgrade`` de la 0005, 0006, 0007 y 0010 quitan columnas de ``users`` con ``DROP COLUMN`` nativo: el
    modo batch recrearía la tabla y su ``DROP TABLE`` borraría en cascada las filas de cada usuario. El de la 0004
    solo borra sus propias tablas (proyectos y ejecuciones): sesiones, auditoría y conexiones siguen intactas."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from tests.conftest import BACKEND_DIR

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    run_migrations("0016")  # _seed_related_rows escribe users.role, que la 0017 quita
    _seed_related_rows()

    command.downgrade(config, "0004")
    columns = {column["name"] for column in inspect(get_engine()).get_columns("users")}
    assert not columns & {"can_run_sql", "can_apply_ddl", "can_write_data", "storage_quota_mb", "color_scheme"}
    assert _related_rows() == RELATED_INTACT

    run_migrations()
    assert _related_rows() == RELATED_INTACT

    command.downgrade(config, "0003")
    tables = set(inspect(get_engine()).get_table_names())
    assert not tables & {"projects", "project_members", "project_connections", "runs", "artifacts", "workers"}
    with get_engine().connect() as connection:
        before_projects = (
            connection.execute(text("SELECT user_id FROM sessions")).scalars().all(),
            connection.execute(text("SELECT actor_user_id FROM audit_log")).scalars().all(),
            connection.execute(text("SELECT owner_id FROM connections")).scalars().all(),
        )
    assert before_projects == RELATED_INTACT[:3]

    # Al volver a subir, el proyecto (borrado con su tabla en la 0003) no vuelve; lo demás sigue intacto.
    run_migrations()
    assert _related_rows() == (*RELATED_INTACT[:3], [])


def test_migration_0016_adds_and_drops_run_error_detail(settings: Settings) -> None:
    """``runs.error_detail`` (ADR-015) se añade y se quita sin recrear ``runs``."""
    from alembic import command
    from alembic.config import Config

    from tests.conftest import BACKEND_DIR

    run_migrations()
    assert "error_detail" in {c["name"] for c in inspect(get_engine()).get_columns("runs")}

    command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), "0015")
    columns = {c["name"] for c in inspect(get_engine()).get_columns("runs")}
    assert "error_detail" not in columns
    assert {"error_code", "error_message"} <= columns

    run_migrations()
    assert "error_detail" in {c["name"] for c in inspect(get_engine()).get_columns("runs")}


def test_migration_0017_drops_legacy_columns_and_keeps_related_rows(settings: Settings) -> None:
    """La 0017 recrea ``users`` sin ``role`` ni ``can_*``. Desde la 1.24.0 (0013) la subida pasa antes por la 0014, que
    escribe datos: aun así ``env.py`` migra con ``foreign_keys=OFF`` y el ``DROP TABLE users`` no borra en cascada
    sesiones, conexiones ni proyectos, ni deja la auditoría sin autor. La bajada repone las columnas desde el rol."""
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    from tests.conftest import BACKEND_DIR

    run_migrations("0013")
    _seed_related_rows()
    engine = get_engine()

    run_migrations()
    assert _related_rows() == RELATED_INTACT
    columns = {c["name"] for c in inspect(engine).get_columns("users")}
    assert not columns & {"role", "can_run_sql", "can_apply_ddl", "can_write_data"}
    assert {"role_id", "language", "color_scheme", "storage_quota_mb"} <= columns
    assert "ix_users_role_id" in {i["name"] for i in inspect(engine).get_indexes("users")}
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1  # el pool recupera las claves foráneas
        builtin = connection.execute(
            text("SELECT r.builtin FROM users u JOIN roles r ON r.id = u.role_id WHERE u.id = 1")
        ).scalar_one()
        assert builtin == "admin"
    with pytest.raises(IntegrityError, match="UNIQUE"), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (username, display_name, password_hash, is_active, failed_attempts, "
                "password_changed_at, created_at, updated_at, role_id) "
                "VALUES ('jefa', 'x', 'x', 1, 0, '2026-11-26', '2026-11-26', '2026-11-26', 1)"
            )
        )

    command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), "0016")
    with engine.connect() as connection:
        legacy = connection.execute(text("SELECT role, can_run_sql, can_apply_ddl, can_write_data FROM users"))
        assert tuple(legacy.one()) == ("admin", 1, 1, 1)
    assert _related_rows() == RELATED_INTACT

    command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), "0013")
    assert _related_rows() == RELATED_INTACT
    run_migrations()
    assert _related_rows() == RELATED_INTACT


def test_migration_0018_converts_saved_params_to_util_bbdd_8(settings: Settings) -> None:
    """W-16.1: la 0018 pasa ``connections.params`` al vocabulario de util_bbdd 8.0.0 (renombrados, TLS por su efecto,
    descartados), deja una fila de auditoría de sistema solo con recuentos y la bajada vuelve a los nombres de 7.x."""
    import json

    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from tests.conftest import BACKEND_DIR

    run_migrations("0017")
    engine = get_engine()
    before = {
        1: ("postgresql", {"host": "db", "dbname": "app", "sslmode": "require", "options": "-c search_path=x"}),
        2: ("sqlserver", {"host": "db", "sql_server_driver": "pyodbc", "encryption": "mandatory", "login_timeout": 5}),
        3: ("oracle", {"host": "db", "database": "ORCL", "protocol": "tcps", "oracle_thick_mode": True}),
        4: ("mysql", {"host": "db", "ssl_ca": "certs/ca.pem"}),
        5: ("postgresql", {"host": "db", "database": "app", "tls_mode": "disable"}),  # ya en 8.0: no cambia
    }
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, username, display_name, password_hash, is_active, failed_attempts, "
                "password_changed_at, created_at, updated_at) "
                "VALUES (1, 'jefa', 'Jefa', 'x', 1, 0, '2026-12-15', '2026-12-15', '2026-12-15')"
            )
        )
        for connection_id, (db_type, params) in before.items():
            connection.execute(
                text(
                    "INSERT INTO connections (id, owner_id, name, db_type, description, params, visibility, read_only, "
                    "created_at, updated_at) VALUES (:id, 1, :name, :db_type, '', :params, 'private', 1, "
                    "'2026-12-15', '2026-12-15')"
                ),
                {"id": connection_id, "name": f"c{connection_id}", "db_type": db_type, "params": json.dumps(params)},
            )

    def stored() -> dict[int, dict[str, object]]:
        with engine.connect() as connection:
            rows = connection.execute(text("SELECT id, params FROM connections ORDER BY id")).all()
        return {row[0]: json.loads(row[1]) for row in rows}

    run_migrations()
    assert stored() == {
        1: {"host": "db", "database": "app", "tls_mode": "require"},
        2: {"host": "db", "driver": "pyodbc", "tls_mode": "verify-full", "connect_timeout": 5},
        3: {"host": "db", "service_name": "ORCL", "tls_mode": "verify-full", "oracle_client_mode": "thick"},
        4: {"host": "db", "tls_ca": "certs/ca.pem", "tls_mode": "verify-full"},
        5: before[5][1],
    }
    with engine.connect() as connection:
        audit = connection.execute(
            text("SELECT actor_user_id, actor_name, action, details FROM audit_log WHERE action LIKE 'connection.%'")
        ).one()
    details = json.loads(audit[3])
    assert audit[:3] == (None, "system", "connection.params_migrate")
    assert details["connections"] == {"mysql": 1, "oracle": 1, "postgresql": 1, "sqlserver": 1}
    assert details["dropped"] == {"postgresql.options": 1}
    assert "search_path" not in audit[3] and "certs/ca.pem" not in audit[3]  # sin valores

    command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), "0017")
    assert stored() == {
        1: {"host": "db", "database": "app", "sslmode": "require"},
        2: {"host": "db", "sql_server_driver": "pyodbc", "encryption": "mandatory", "login_timeout": 5},
        3: {"host": "db", "service_name": "ORCL", "protocol": "tcps", "oracle_thick_mode": True},
        4: {"host": "db", "ssl_ca": "certs/ca.pem", "ssl_verify_cert": True, "ssl_verify_identity": True},
        5: {"host": "db", "database": "app", "sslmode": "disable"},
    }

    run_migrations()
    assert stored()[1] == {"host": "db", "database": "app", "tls_mode": "require"}
    assert stored()[4] == {"host": "db", "tls_ca": "certs/ca.pem", "tls_mode": "verify-full"}


def test_migration_0019_oracle_client_path_is_thick(settings: Settings) -> None:
    """La 0019 corrige la 0018: un Oracle con ``oracle_client_path`` era thick en 7.x aunque no lo dijera."""
    import json

    from sqlalchemy import text

    run_migrations("0017")
    engine = get_engine()
    net = {"host": "db", "service_name": "S"}
    before = {
        1: {**net, "oracle_client_path": "instantclient_19_32"},  # «modo legacy» de 7.x
        2: {**net, "oracle_client_path": "/ic", "oracle_thick_mode": False},  # la 0018 lo dejaba en thin
        3: {**net, "oracle_client_path": "/ic", "oracle_thick_mode": True},
        4: {**net, "oracle_thick_mode": False},  # sin ruta: thin de verdad
        5: {**net, "oracle_client_path": ""},
    }
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, username, display_name, password_hash, is_active, failed_attempts, "
                "password_changed_at, created_at, updated_at) "
                "VALUES (1, 'jefa', 'Jefa', 'x', 1, 0, '2026-12-15', '2026-12-15', '2026-12-15')"
            )
        )
        for connection_id, params in before.items():
            connection.execute(
                text(
                    "INSERT INTO connections (id, owner_id, name, db_type, description, params, visibility, read_only, "
                    "created_at, updated_at) VALUES (:id, 1, :name, 'oracle', '', :params, 'private', 1, "
                    "'2026-12-15', '2026-12-15')"
                ),
                {"id": connection_id, "name": f"c{connection_id}", "params": json.dumps(params)},
            )

    run_migrations()
    with engine.connect() as connection:
        stored = {row[0]: json.loads(row[1]) for row in connection.execute(text("SELECT id, params FROM connections"))}
        audits = connection.execute(
            text("SELECT details FROM audit_log WHERE action = 'connection.params_migrate' ORDER BY id")
        ).all()
    assert stored == {
        1: {**net, "oracle_client_path": "instantclient_19_32", "oracle_client_mode": "thick"},
        2: {**net, "oracle_client_path": "/ic", "oracle_client_mode": "thick"},
        3: {**net, "oracle_client_path": "/ic", "oracle_client_mode": "thick"},
        4: {**net, "oracle_client_mode": "thin"},
        5: {**net, "oracle_client_path": ""},
    }
    assert json.loads(audits[-1][0])["connections"] == {"oracle": 2}  # la 0019: 1 y 2 (la 3 ya la dejó la 0018)
    assert "instantclient" not in audits[-1][0]  # sin valores
