"""W-08: carga y volcado crean solo el engine de SQLAlchemy, sin la conexión directa de ``SyncDatabaseManager``."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from app.integrations.util_bbdd.catalog import build_params
from app.integrations.util_bbdd.dump import DumpOptions, Endpoint, build_preview
from app.integrations.util_bbdd.engine import create_sync_engine, sync_engine


def _no_manager(*_: Any, **__: Any) -> Any:
    raise AssertionError("SyncDatabaseManager abre una conexión directa que no se usa")


def test_sync_engine_connects_and_disposes(tmp_path: Path) -> None:
    from sqlalchemy import text

    params = build_params("sqlite", {"database": str(tmp_path / "x.db")})
    with sync_engine("sqlite", params) as engine:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar() == 1
        pool = engine.pool

    assert pool.checkedout() == 0


def test_create_sync_engine_validates_like_the_manager() -> None:
    from util_bbdd.exceptions import DatabaseException

    with pytest.raises(DatabaseException):
        create_sync_engine("postgresql", {"host": "127.0.0.1", "port": "no es un puerto", "database": "x"})


def test_dump_preview_does_not_build_a_manager(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import util_bbdd

    for name in ("o.db", "d.db"):
        con = sqlite3.connect(tmp_path / name)
        con.execute("CREATE TABLE t (id INTEGER PRIMARY KEY)")
        con.close()
    monkeypatch.setattr(util_bbdd, "SyncDatabaseManager", _no_manager)
    source = Endpoint("sqlite", build_params("sqlite", {"database": str(tmp_path / "o.db")}), None)
    target = Endpoint("sqlite", build_params("sqlite", {"database": str(tmp_path / "d.db")}), None)

    preview = build_preview(source, target, DumpOptions())

    assert [t["table"] for t in preview["tables"]] == ["t"]
