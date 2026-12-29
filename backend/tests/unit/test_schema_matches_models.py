"""El esquema que dejan las migraciones es el que describen los modelos (Alembic no lo comprueba solo)."""

from __future__ import annotations

import re
from typing import Any

import pytest
from sqlalchemy import Engine, Inspector, create_engine, inspect

import app.db.models  # noqa: F401  (registra los modelos)
from app.core.config import Settings
from app.db.base import Base
from app.db.session import get_engine
from tests.conftest import run_migrations


def _indexes(engine: Engine) -> set[str]:
    """``CREATE INDEX`` normalizado: el inspector no lee los índices sobre expresiones."""
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT sql FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL")
        return {re.sub(r'\s+|"', "", str(row[0])).lower() for row in rows}


def _tables(engine: Engine) -> set[str]:
    return set(inspect(engine).get_table_names()) - {"alembic_version"}


def _describe(inspector: Inspector, table: str) -> dict[str, Any]:
    """Lo que debe coincidir. Los nombres de las restricciones y los valores por defecto quedan fuera."""
    return {
        "columnas": {c["name"]: (str(c["type"]), c["nullable"]) for c in inspector.get_columns(table)},
        "clave": inspector.get_pk_constraint(table)["constrained_columns"],
        "foráneas": sorted(
            (fk["constrained_columns"], fk["referred_table"], fk["referred_columns"], fk["options"].get("ondelete"))
            for fk in inspector.get_foreign_keys(table)
        ),
        "comprobaciones": sorted(re.sub(r"\s+", " ", c["sqltext"]) for c in inspector.get_check_constraints(table)),
        "únicas": sorted(u["column_names"] for u in inspector.get_unique_constraints(table)),
    }


@pytest.fixture
def from_models() -> Engine:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)  # fallaba: un ``CHECK`` nombraba una columna retirada
    return engine


@pytest.mark.filterwarnings("ignore:Skipped unsupported reflection:sqlalchemy.exc.SAWarning")
def test_migrations_and_models_describe_the_same_schema(settings: Settings, from_models: Engine) -> None:
    run_migrations()

    assert _tables(get_engine()) == _tables(from_models)
    assert _indexes(get_engine()) == _indexes(from_models)
    migrated, modelled = inspect(get_engine()), inspect(from_models)
    for table in sorted(_tables(from_models)):
        assert _describe(migrated, table) == _describe(modelled, table), table
