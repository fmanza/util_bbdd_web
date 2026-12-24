"""Avisos y motivos de util_bbdd en el idioma de quien consulta (ADR-015): plan, informes de la migración y volcado.

Los ficheros de la ejecución se guardan en español, que es como los escribe la librería, y se traducen al leerlos con sus
propios catálogos (util_bbdd 10.0.0). Los datos (nombres, tipos, SQL) y los errores del motor no cambian, y un texto que la
librería no reconoce sale tal cual. El idioma de los Excel es otro: el que se eligió al lanzar la ejecución.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Final

from app.integrations.util_bbdd.excel_reports import ReportLocale

#: Sus alternativas son valores de ``type_overrides``: la pantalla las busca en el catálogo de tipos.
TYPE_CHOICE: Final = "TYPE_CHOICE_AVAILABLE"


def localize_plan(plan: dict[str, Any], locale: ReportLocale) -> dict[str, Any]:
    """``plan.json`` con sus avisos en ``locale``; sirve también para los planes de versiones anteriores."""
    if locale == "es":
        return plan
    return {**plan, "warnings": [_plan_warning(warning, locale) for warning in plan.get("warnings") or []]}


def localize_report(report: dict[str, Any], locale: ReportLocale) -> dict[str, Any]:
    """``report.json`` del modo seco, de la aplicación o de borrar lo creado, con sus motivos en ``locale``."""
    if locale == "es":
        return report
    data = _with_texts(report, locale, "error")
    for name, fields in (
        ("missing_references", ("detail",)),
        ("failures", ("error", "detail")),
        ("kept", ("detail",)),
        ("views", ("error",)),
        ("objects", ("statement", "error")),
    ):
        if data.get(name):
            data[name] = [_with_texts(item, locale, *fields) for item in data[name]]
    if data.get("skipped"):
        data["skipped"] = [
            {**item, "reference": _with_texts(item["reference"], locale, "detail")} for item in data["skipped"]
        ]
    if data.get("undo"):
        data["undo"] = localize_report(data["undo"], locale)
    return data


def localize_dump_preview(preview: dict[str, Any], locale: ReportLocale) -> dict[str, Any]:
    """``preview.json`` del volcado con sus avisos en ``locale``; sin ``key`` (antes de la 3.18.0) siguen en español."""
    if locale == "es":
        return preview
    return {**preview, "warnings": [_dump_warning(warning, locale) for warning in preview.get("warnings") or []]}


def _dump_warning(warning: dict[str, Any], locale: ReportLocale) -> dict[str, Any]:
    from util_bbdd.dump import DumpPlanWarning

    saved = DumpPlanWarning(
        warning["code"],
        warning["message"],
        warning.get("table"),
        warning.get("key"),
        warning.get("params") or {},
    )
    try:
        return {**warning, "message": saved.localized(locale)}
    except KeyError:  # guardado con otra versión de util_bbdd, que tenía otra clave u otros datos
        return warning


def _plan_warning(warning: dict[str, Any], locale: ReportLocale) -> dict[str, Any]:
    from util_bbdd.migrate import MigrationWarning

    fields = MigrationWarning.__dataclass_fields__
    known = {name: value for name, value in warning.items() if name in fields}
    known["proposals"] = tuple(warning.get("proposals") or ())
    translated = asdict(MigrationWarning(**known).translated(locale))
    translated["proposals"] = list(
        known["proposals"] if warning.get("code") == TYPE_CHOICE else translated["proposals"]
    )
    return {**warning, **translated}


def _with_texts(item: dict[str, Any], locale: ReportLocale, *names: str) -> dict[str, Any]:
    return {**item, **{name: _text(item[name], locale) for name in names if item.get(name)}}


def _text(text: str, locale: ReportLocale) -> str:
    """Un texto suelto de ``migrate``: la librería solo publica su traducción a través de un aviso."""
    from util_bbdd.migrate import MigrationWarning

    # Como alternativa y no como mensaje: así se traducen también los que mezclan trozos suyos con nombres.
    (translated,) = MigrationWarning("", None, "TABLE", "", "", proposals=(text,)).translated(locale).proposals
    return translated
