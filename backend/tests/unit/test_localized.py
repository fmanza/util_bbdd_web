"""Avisos y motivos de util_bbdd en el idioma de quien consulta: plan, informes de la migración y volcado."""

from __future__ import annotations

import copy
from typing import Any

from app.integrations.util_bbdd.localized import localize_dump_preview, localize_plan, localize_report


def _warning(**changes: Any) -> dict[str, Any]:
    base = {
        "table": "t", "column": "c", "category": "TYPE", "target_type": "BIGINT", "message": "BIT mapeado a BIGINT",
        "severity": "WARNING", "source_type": "BIT", "proposals": [], "code": None,
    }  # fmt: skip
    return {**base, **changes}


def _english(**changes: Any) -> dict[str, Any]:
    (warning,) = localize_plan({"warnings": [_warning(**changes)]}, "en")["warnings"]
    return dict(warning)


def test_plan_warnings_are_translated_and_the_stored_plan_does_not_change() -> None:
    plan = {"tables": [], "warnings": [_warning(proposals=["BIGINT -- microsegundos"])]}
    stored = copy.deepcopy(plan)

    english = localize_plan(plan, "en")

    assert english["warnings"][0]["message"] == "BIT mapped to BIGINT"
    assert english["warnings"][0]["proposals"] == ["BIGINT -- microseconds"]
    assert plan == stored
    assert localize_plan(plan, "es") == stored


def test_type_choices_keep_the_values_of_the_type_catalog() -> None:
    """La pantalla las busca tal cual para ofrecer el cambio de tipo."""
    proposals = ["BIGINT -- microsegundos", "VARCHAR(30)"]

    assert _english(code="TYPE_CHOICE_AVAILABLE", proposals=proposals)["proposals"] == proposals


def test_warnings_of_util_bbdd_11_1_and_11_2_have_an_english_text() -> None:
    """Los que la web enseña con el mensaje de la librería."""
    omitted = "la cláusula será omitida y el destino rechazará borrar una fila que tenga hijas"
    oracle = _english(
        category="FOREIGN_KEY", code="FK_ON_DELETE_IGNORED",
        message=f"FK 'f': ON DELETE SET DEFAULT no soportado en Oracle; {omitted}",
    )  # fmt: skip
    cascade = _english(
        category="FOREIGN_KEY", code="FK_ON_DELETE_IGNORED",
        message="FK 'f' de 'a' a 'b': SQL Server no admite ON DELETE CASCADE porque la cascada que empieza en 'r' "
        f"llegaría más de una vez a 'x' (error 1785); {omitted}",
    )  # fmt: skip

    assert "is not supported in Oracle" in oracle["message"] and "error 1785" in cascade["message"]
    assert "cláusula" not in oracle["message"] + cascade["message"]


def test_names_and_unknown_texts_and_fields_stay_as_they_are() -> None:
    renamed = _english(category="IDENTIFIER", target_type="tiene filas", message="texto de otra versión", nuevo=1)

    assert (renamed["target_type"], renamed["message"], renamed["nuevo"]) == ("tiene filas", "texto de otra versión", 1)


def test_report_reasons_are_translated_and_engine_errors_are_not() -> None:
    reference = {"table": "a", "detail": "La columna x es INT y b.y es BIGINT"}
    kept = {"kind": "table", "name": "t", "reason": "has_rows", "detail": "tiene filas"}
    engine = 'relation "x" already exists'
    report = {
        "missing_references": [reference],
        "skipped": [{"position": 3, "statement": "ALTER TABLE a", "reference": reference}],
        "failures": [{"position": 1, "statement": "CREATE TABLE x", "error": engine, "detail": None}],
        "objects": [{"statement": "índice ix (x)", "error": engine}],
        "undo": {"kept": [kept], "error": None},
        "error": engine,
    }
    stored = copy.deepcopy(report)

    english = localize_report(report, "en")

    translated = {"table": "a", "detail": "Column x is INT and b.y is BIGINT"}
    assert english["missing_references"] == [translated] and english["skipped"][0]["reference"] == translated
    assert english["failures"] == report["failures"] and english["error"] == engine
    assert english["objects"] == [{"statement": "index ix (x)", "error": engine}]
    assert english["undo"]["kept"] == [{**kept, "detail": "it has rows"}]
    assert report == stored and localize_report(report, "es") == stored


def test_previews_without_key_or_with_an_unknown_one_stay_in_spanish() -> None:
    old = {"code": "TYPE_NARROWING", "table": "t", "message": "v: texto de 50 a 5 caracteres."}
    unknown = {**old, "key": "dump.warning.no_existe", "params": {"column": "v"}}
    incomplete = {**old, "key": "dump.warning.narrowing_text", "params": {"column": "v"}}
    warnings = [old, unknown, incomplete]

    assert localize_dump_preview({"warnings": warnings}, "en")["warnings"] == warnings
