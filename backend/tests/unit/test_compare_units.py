"""Fase 6: parámetros de ``compare``, schema por lado, etiquetas sin infraestructura, JSON del diff y evolución."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.api.v1.schemas_diff import SchemaDiffOut
from app.domain.runs.diff import evolution, leaf_items
from app.domain.runs.errors import RunParamsError
from app.domain.runs.operations import get_operation, validate_params
from app.integrations.util_bbdd.compare import (
    CompareOptions,
    SchemaNotFoundError,
    Side,
    SideError,
    diff_to_dict,
    progress_phases,
    read_diff,
    resolve_schema,
    sql_dialect_for,
)
from app.jobs.context import JobContext
from app.jobs.operations.compare import _job_error, _mermaid_js

# --- parámetros --------------------------------------------------------------------------------------------------


def _validate(params: dict[str, object]) -> dict[str, object]:
    return validate_params(get_operation("compare"), params)


def test_compare_defaults() -> None:
    params = _validate({"source_connection": "a", "target_connection": "b"})

    assert (params["tables"], params["views"], params["routines"]) == (True, True, False)
    assert (params["html"], params["word"], params["sql"], params["sql_dialect"]) == (True, False, True, "auto")


@pytest.mark.parametrize(
    "bad",
    [
        {"source_connection": "a"},
        {"source_connection": "a", "target_connection": "b", "tables": False, "views": False},
        {"source_connection": "a", "target_connection": "b", "target_schema": "x;y"},
        {"source_connection": "a", "target_connection": "b", "sql_dialect": "db2"},
        {"source_connection": "a", "target_connection": "b", "word_template_path": "/tmp/x.docx"},  # noqa: S108
    ],
)
def test_compare_rejects(bad: dict[str, object]) -> None:
    with pytest.raises(RunParamsError):
        _validate(bad)


def test_compare_form_has_two_connections_and_groups() -> None:
    params = {p.name: p for p in get_operation("compare").params}

    assert params["source_connection"].type == params["target_connection"].type == "connection"
    assert params["indexes"].group == "scope" and params["sql"].group == "reports"
    assert params["sql_dialect"].options is not None and "auto" in params["sql_dialect"].options


# --- capa de integración -----------------------------------------------------------------------------------------


class _Dialect:
    def __init__(self, normalize: bool) -> None:
        self.requires_name_normalize = normalize

    def denormalize_name(self, name: str) -> str:
        return name.upper() if name.islower() else name


def test_resolve_schema_exact_and_case_insensitive() -> None:
    plain = _Dialect(normalize=False)

    assert resolve_schema("source", None, ["dbo"], plain) is None
    assert resolve_schema("source", "dbo", ["dbo", "sales"], plain) == "dbo"
    assert resolve_schema("source", "DBO", ["dbo", "sales"], plain) == "dbo"


def test_resolve_schema_oracle_uses_the_normalized_name() -> None:
    oracle = _Dialect(normalize=True)

    # SQLAlchemy entrega ``bench`` para el schema real ``BENCH``; el Inspector espera ``bench``.
    assert resolve_schema("target", "BENCH", ["bench", "system"], oracle) == "bench"
    assert resolve_schema("target", "bench", ["bench", "system"], oracle) == "bench"


def test_resolve_schema_missing_or_ambiguous() -> None:
    with pytest.raises(SchemaNotFoundError, match="target"):
        resolve_schema("target", "nope", ["dbo"], _Dialect(normalize=False))
    with pytest.raises(SchemaNotFoundError, match="source"):
        resolve_schema("source", "ab", ["Ab", "aB"], _Dialect(normalize=False))


@pytest.mark.parametrize(
    ("option", "target", "expected"),
    [("auto", "postgresql", "postgresql"), ("auto", "hsqldb", "generic"), ("mysql", "oracle", "mysql")],
)
def test_sql_dialect(option: str, target: str, expected: str) -> None:
    assert sql_dialect_for(option, target) == expected


def test_labels_and_json_have_no_infrastructure(tmp_path: Path) -> None:
    """G23: la web pasa ``alias (motor) [schema]`` a util_bbdd; ni el diff ni su JSON llevan la ruta del fichero."""
    from sqlalchemy import create_engine, inspect, text
    from util_bbdd.comparar import SchemaComparator

    engines = []
    for name, ddl in (("origen.db", "CREATE TABLE t (a INTEGER)"), ("destino.db", "CREATE TABLE t (a TEXT)")):
        engine = create_engine(f"sqlite:///{tmp_path / name}")
        with engine.begin() as conn:
            conn.execute(text(ddl))
        engines.append(engine)
    source = Side("sqlite", {"database": str(tmp_path / "origen.db")}, "main", "origen")
    target = Side("sqlite", {"database": str(tmp_path / "destino.db")}, None, "destino")

    diff = SchemaComparator().compare(
        inspect(engines[0]), inspect(engines[1]), source_label=source.label, target_label=target.label
    )
    data = read_diff(json.loads(json.dumps(diff_to_dict(diff))))

    assert data["source_label"] == "origen (sqlite) [main]" and data["target_label"] == "destino (sqlite)"
    assert str(tmp_path) not in repr(data) and "sqlite:///" not in repr(data)
    assert (data["format"], data["format_version"]) == ("util_bbdd.schema_diff", 1)
    assert (data["has_differences"], data["total_leaf_differences"]) == (True, 1)
    for engine in engines:
        engine.dispose()


def test_read_diff_has_what_util_bbdd_980_compares(tmp_path: Path) -> None:
    """Restricciones, acciones de las claves foráneas, definición de los índices y lo que no se ha comparado."""
    from sqlalchemy import create_engine, inspect, text
    from util_bbdd.comparar import SchemaComparator

    engines = []
    for name, op, action, order in (("a.db", ">", " ON DELETE CASCADE", " DESC"), ("b.db", ">=", "", "")):
        engine = create_engine(f"sqlite:///{tmp_path / name}")
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE p (id INTEGER PRIMARY KEY)"))
            conn.execute(
                text(
                    f"CREATE TABLE t (a INTEGER, g INTEGER AS (a + 1), CONSTRAINT ck CHECK (a {op} 1), "
                    f"CONSTRAINT f FOREIGN KEY (a) REFERENCES p (id){action})"
                )
            )
            conn.execute(text(f"CREATE INDEX i ON t (a{order})"))
        engines.append(engine)

    diff = SchemaComparator().compare(inspect(engines[0]), inspect(engines[1]))
    data = SchemaDiffOut.model_validate(read_diff(json.loads(json.dumps(diff_to_dict(diff)))))

    (table,) = data.table_diffs
    assert [(c.constraint_name, c.source_definition) for c in table.constraint_diffs] == [("ck", "(a > 1)")]
    assert [(f.source_reference, f.target_reference) for f in table.fk_diffs] == [("p ON DELETE CASCADE", "p")]
    assert [(i.source_text, i.target_text) for i in table.index_diffs] == [("a DESC", "a")]
    assert [(n.code, n.object_name) for n in data.not_compared] == [("DEFINITION_UNAVAILABLE", "t.g")]
    leaves = {(i.kind, i.name, i.source) for i in leaf_items(data.model_dump())}
    assert leaves == {
        ("constraint", "ck", "(a > 1)"),
        ("foreign_key", "f", "a → p ON DELETE CASCADE"),
        ("index", "i", "a DESC"),
    }
    for engine in engines:
        engine.dispose()


def test_unnamed_constraints_are_told_apart() -> None:
    constraints = [
        {
            "constraint_name": "",
            "constraint_type": kind,
            "status": "modified",
            "source_definition": s,
            "target_definition": "",
        }
        for kind, s in (("CHECK", "(a > 1)"), ("CHECK", "(b > 1)"), ("PRIMARY KEY", "a, b"))
    ]
    items = leaf_items({"table_diffs": [{"table_name": "t", "status": "modified", "constraint_diffs": constraints}]})
    assert [i.name for i in items] == ["(a > 1)", "(b > 1)", "PRIMARY KEY"]


def test_job_errors_name_the_side_without_driver_text() -> None:
    class DriverError(Exception):
        pass

    error = _job_error(SideError("target", DriverError("host=10.0.0.7 password=secreto")))

    assert error.message.render("es").startswith("Destino:")
    assert "secreto" not in error.message.render("es") and "10.0.0.7" not in error.message.render("es")
    assert _job_error(SchemaNotFoundError("source", "x")).code == "invalid_params"


# --- evolución ---------------------------------------------------------------------------------------------------

BASELINE: dict[str, Any] = {
    "source_label": "a (sqlite)",
    "target_label": "b (sqlite)",
    "table_diffs": [
        {"table_name": "facturas", "status": "added"},
        {
            "table_name": "Clientes",
            "status": "modified",
            "column_diffs": [
                {"column_name": "nombre", "attribute": "type", "source_value": "VARCHAR(80)", "target_value": "TEXT"}
            ],
            "index_diffs": [],
            "fk_diffs": [],
            "comment_diffs": [
                {"object_name": "Clientes", "column_name": None, "source_comment": "x", "target_comment": ""}
            ],
        },
    ],
    "view_diffs": [{"view_name": "v", "status": "modified"}],
    "routine_diffs": [],
}


def test_leaf_items_cover_every_kind() -> None:
    kinds = {(i.kind, i.name, i.attribute) for i in leaf_items(BASELINE)}

    assert kinds == {
        ("table", "facturas", None),
        ("column", "nombre", "type"),
        ("comment", "Clientes", "table"),
        ("view", "v", None),
    }


def test_evolution_new_resolved_persisting_and_case() -> None:
    current: dict[str, Any] = {
        **BASELINE,
        "table_diffs": [
            {
                "table_name": "clientes",  # mismo objeto aunque cambie la caja
                "status": "modified",
                "column_diffs": [
                    {"column_name": "nombre", "attribute": "type", "source_value": "VARCHAR(80)", "target_value": "X"},
                    {"column_name": "email", "attribute": "existence", "source_value": "1", "target_value": "0"},
                ],
            }
        ],
        "view_diffs": [],
    }

    result = evolution(current, BASELINE)

    assert {(i.kind, i.name) for i in result.new} == {("column", "email")}
    assert {(i.kind, i.name) for i in result.resolved} == {
        ("table", "facturas"),
        ("comment", "Clientes"),
        ("view", "v"),
    }
    assert [(i.name, i.target) for i in result.persisting] == [("nombre", "X")]
    assert result.labels_match is True
    assert evolution({**current, "target_label": "c (sqlite)"}, BASELINE).labels_match is False


#: ``schema_diff.json`` de un run de la 1.1.0 (formato 1 propio de la web: ``dataclasses.asdict`` + contadores).
_LEGACY_DIFF: dict[str, Any] = {
    "source_label": "origen (sqlite)",
    "target_label": "destino (sqlite)",
    "table_diffs": [
        {
            "table_name": "clientes",
            "status": "modified",
            "column_diffs": [
                {"column_name": "nombre", "attribute": "nullable", "source_value": "False", "target_value": "True"}
            ],
            "index_diffs": [],
            "fk_diffs": [],
            "comment_diffs": [],
        }
    ],
    "view_diffs": [],
    "routine_diffs": [],
    "summary": "Tablas: 0 añadidas, 0 eliminadas, 1 modificadas",
    "source_short_label": "origen",
    "target_short_label": "destino",
    "format": 1,
    "has_differences": True,
    "total_differences": 1,
    "total_leaf_differences": 1,
}


def test_read_diff_rejects_the_legacy_format() -> None:
    """Desde la 2.2.0 el formato 1 propio de la web (runs de la 1.1.0) ya no se lee (D8)."""
    with pytest.raises(ValueError):
        read_diff(_LEGACY_DIFF)


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"format": 2},
        {"format": "util_bbdd.schema_diff", "format_version": 99, "source_label": "a", "target_label": "b"},
        {"format": "util_bbdd.schema_diff", "format_version": 1, "source_label": "a"},
    ],
)
def test_read_diff_rejects_unknown_or_broken_files(data: Any) -> None:
    with pytest.raises(ValueError):
        read_diff(data)


@pytest.mark.parametrize(
    ("options", "phases"),
    [
        (CompareOptions(), ("metadata", "tables", "views")),
        (CompareOptions(routines=True), ("metadata", "tables", "views", "routines")),
        (CompareOptions(tables=False, routines=True), ("views", "routines")),
    ],
)
def test_progress_phases_follow_the_options(options: CompareOptions, phases: tuple[str, ...]) -> None:
    """GAPS G1: las fases del porcentaje son las que ``SchemaComparator.compare()`` emite con esas opciones."""
    assert progress_phases(options) == phases


def test_missing_mermaid_js_falls_back_to_text(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """``UBW_MERMAID_JS`` que no existe: aviso y el informe se genera sin Mermaid en vez de fallar."""
    existing = tmp_path / "mermaid.min.js"
    existing.write_text("", encoding="utf-8")
    logger = logging.getLogger("test.compare")

    def ctx(path: Path | None) -> JobContext:
        return cast(JobContext, SimpleNamespace(settings=SimpleNamespace(mermaid_js=path), logger=logger))

    assert _mermaid_js(ctx(None)) is None
    assert _mermaid_js(ctx(existing)) == existing
    with caplog.at_level(logging.WARNING, logger="test.compare"):
        assert _mermaid_js(ctx(tmp_path / "falta.js")) is None
    assert "UBW_MERMAID_JS" in caplog.text
