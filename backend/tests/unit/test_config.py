from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import Settings
from app.db.session import SQLITE_PRAGMAS, build_engine


def test_database_url_points_to_config_db(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)

    assert settings.database_url == f"sqlite:///{(tmp_path / 'config.db').as_posix()}"


def test_secrets_are_not_rendered(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, app_secret_key="muy-secreta")  # type: ignore[arg-type]

    assert "muy-secreta" not in repr(settings)


def test_secrets_read_from_docker_secrets_dir(tmp_path: Path) -> None:
    (tmp_path / "ubw_app_secret_key").write_text("desde-secret", encoding="utf-8")

    settings = Settings(_secrets_dir=tmp_path)  # type: ignore[call-arg]

    assert settings.app_secret_key is not None
    assert settings.app_secret_key.get_secret_value() == "desde-secret"


def test_sqlite_pragmas_applied(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{(tmp_path / 'c.db').as_posix()}")
    with engine.connect() as conn:
        journal = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
        fks = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
    engine.dispose()

    assert len(SQLITE_PRAGMAS) == 4
    assert journal == "wal"
    assert fks == 1


def test_util_bbdd_engines_available() -> None:
    from util_bbdd import SyncDatabaseManager

    assert {"oracle", "postgresql", "sqlserver", "sqlite"} <= set(SyncDatabaseManager.get_supported_db_types())


def test_database_errors_do_not_show_the_parameters() -> None:
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError

    from app.db.session import build_engine

    engine = build_engine("sqlite://")
    with engine.connect() as connection, pytest.raises(SQLAlchemyError) as error:
        connection.execute(text("SELECT * FROM no_existe WHERE a = :clave"), {"clave": "hash-secreto"})
    assert "hash-secreto" not in str(error.value)
