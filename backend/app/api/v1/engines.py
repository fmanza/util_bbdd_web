"""``/api/v1/engines``: catálogo de motores de util_bbdd con su matriz de capacidades."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser
from app.api.v1.schemas import (
    EngineDetailOut,
    EngineOut,
    FallbackChoicesOut,
    ReadinessCheckOut,
    TypeChoiceOut,
)
from app.domain import engines
from app.domain.runs.operations import TARGET_VERSION_PATTERN

router = APIRouter(prefix="/engines", tags=["engines"])

_401: dict[int | str, dict[str, Any]] = {401: {"description": "No autenticado"}}


@router.get("", response_model=list[EngineOut], summary="Listar motores", responses=_401)
def list_engines(_: CurrentUser) -> list[EngineOut]:
    """Motores soportados por util_bbdd, drivers instalados y capacidades verificadas."""
    return [EngineOut.model_validate(e) for e in engines.get_catalog()]


@router.get(
    "/migration/type-choices",
    response_model=list[TypeChoiceOut],
    summary="Tipos con alternativas en la migración DDL",
    responses={**_401, 404: {"description": "Par de motores no soportado"}},
)
def migration_type_choices(
    _: CurrentUser,
    source: Annotated[str, Query(min_length=1, max_length=32, description="Motor origen")],
    target: Annotated[str, Query(min_length=1, max_length=32, description="Motor destino")],
    target_version: Annotated[
        str | None,
        Query(
            pattern=TARGET_VERSION_PATTERN,
            description="Versión del motor destino (p. ej. 10.11, 23, 16.0): solo las alternativas que tiene",
        ),
    ] = None,
    oracle_max_string_size: Annotated[
        Literal["4000", "32767"] | None,
        Query(
            description=(
                "MAX_STRING_SIZE de Oracle destino: con 4000 no se ofrecen las alternativas que exigen EXTENDED"
            ),
        ),
    ] = None,
) -> list[TypeChoiceOut]:
    """Tipos origen cuyo tipo destino se puede elegir con ``type_overrides`` en ``migrate_plan`` (util_bbdd 6.0.0)."""
    size = int(oracle_max_string_size) if oracle_max_string_size else None
    return [TypeChoiceOut.model_validate(c) for c in engines.get_type_choices(source, target, target_version, size)]


@router.get(
    "/migration/fallback-choices",
    response_model=FallbackChoicesOut,
    summary="Tipo real de number_fallback y numeric_fallback",
    responses={**_401, 404: {"description": "Motor destino no soportado"}},
)
def migration_fallback_choices(
    _: CurrentUser,
    target: Annotated[str, Query(min_length=1, max_length=32, description="Motor destino")],
) -> FallbackChoicesOut:
    """Tipo que emite el destino para cada valor de ``number_fallback`` y ``numeric_fallback`` (util_bbdd 9.1.0)."""
    return FallbackChoicesOut.model_validate(engines.get_fallback_choices(target))


@router.get(
    "/{db_type}",
    response_model=EngineDetailOut,
    summary="Ficha de un motor",
    responses={**_401, 404: {"description": "Motor no soportado"}},
)
def get_engine(db_type: str, _: CurrentUser) -> EngineDetailOut:
    """Descripción, versiones, drivers, características y parámetros de conexión del motor."""
    return EngineDetailOut.model_validate(engines.get_engine(db_type))


@router.get(
    "/{db_type}/readiness-checks",
    response_model=list[ReadinessCheckOut],
    summary="Comprobaciones del readiness de un motor",
    responses={**_401, 404: {"description": "Motor no soportado"}},
)
def get_readiness_checks(db_type: str, _: CurrentUser) -> list[ReadinessCheckOut]:
    """Qué revisa el readiness del motor y por qué (``readiness_catalog`` de util_bbdd 8.0.0), sin conectar: sirve para
    preparar la base de datos antes de crear la conexión."""
    return [ReadinessCheckOut.model_validate(c) for c in engines.get_readiness_checks(db_type)]
