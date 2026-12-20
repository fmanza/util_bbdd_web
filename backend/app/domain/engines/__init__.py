"""Catálogo de motores (Fase 2): fachada de dominio sobre ``integrations/util_bbdd/catalog``."""

from __future__ import annotations

from app.domain.connections.errors import EngineNotFoundError
from app.i18n import Msg, current_lang
from app.integrations.util_bbdd.catalog import (
    EngineDetail,
    FallbackChoices,
    ReadinessCheck,
    TypeChoiceSpec,
    UnknownEngineError,
    engine_detail,
    list_engines,
    migration_fallback_choices,
    migration_type_choices,
    readiness_checks,
)


def get_catalog() -> list[EngineDetail]:
    """Todos los motores de util_bbdd con su matriz de capacidades."""
    return list_engines(current_lang())


def get_engine(db_type: str) -> EngineDetail:
    """Ficha de un motor, con los textos de los parámetros en el idioma de la petición (ADR-015).

    Raises:
        EngineNotFoundError: util_bbdd no lo soporta.
    """
    try:
        return engine_detail(db_type.strip().lower(), current_lang())
    except UnknownEngineError:
        raise EngineNotFoundError(Msg("engines.not_supported", db_type=db_type)) from None


def get_readiness_checks(db_type: str) -> tuple[ReadinessCheck, ...]:
    """Qué revisa el readiness en ``db_type`` y por qué, en el idioma de la petición (util_bbdd 8.0.0, G82).

    Raises:
        EngineNotFoundError: util_bbdd no lo soporta.
    """
    try:
        return readiness_checks(db_type.strip().lower(), current_lang())
    except UnknownEngineError:
        raise EngineNotFoundError(Msg("engines.not_supported", db_type=db_type)) from None


def get_type_choices(
    source_engine: str,
    target_engine: str,
    target_version: str | None = None,
    oracle_max_string_size: int | None = None,
) -> tuple[TypeChoiceSpec, ...]:
    """Tipos con alternativas de tipo destino al migrar de ``source_engine`` a ``target_engine`` (util_bbdd 6.0.0).

    Con ``target_version`` (util_bbdd 9.1.0), solo las alternativas de esa versión del destino o anteriores. Con
    ``oracle_max_string_size`` (util_bbdd 9.2.0), solo las que caben en ese ``MAX_STRING_SIZE`` de Oracle.

    Raises:
        EngineNotFoundError: Par no soportado por la migración.
    """
    try:
        return migration_type_choices(
            source_engine.strip().lower(), target_engine.strip().lower(), target_version, oracle_max_string_size
        )
    except UnknownEngineError:
        raise EngineNotFoundError(Msg("engines.not_supported", db_type=f"{source_engine} → {target_engine}")) from None


def get_fallback_choices(target_engine: str) -> FallbackChoices:
    """Tipo que emite ``target_engine`` para cada valor de ``number_fallback`` y ``numeric_fallback`` (util_bbdd 9.1.0).

    Raises:
        EngineNotFoundError: ``target_engine`` no es destino de la migración.
    """
    try:
        return migration_fallback_choices(target_engine.strip().lower())
    except UnknownEngineError:
        raise EngineNotFoundError(Msg("engines.not_supported", db_type=target_engine)) from None
