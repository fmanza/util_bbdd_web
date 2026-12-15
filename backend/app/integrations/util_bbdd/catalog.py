"""Catálogo de motores de util_bbdd traducido a tipos propios (Fase 2).

Combina ``get_db_type_info_static`` (ficha y ``default_driver``), la matriz de capacidades ``get_engine_capabilities``
y el estado de los drivers ``get_driver_status`` (util_bbdd 4.6.0, GAPS G5, G8, G10 y G14). Los parámetros de
conexión salen de ``get_connection_spec`` (util_bbdd 8.0.0, GAPS G78), con su clase (secreto, host, puerto, ruta,
bloqueado); una clase que la web no conoce se trata como bloqueada. Los motores de migración salen de
``MigrationPlanner.supported_sources/targets`` (util_bbdd 4.3.0, GAPS G4).
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from functools import cache
from typing import Any, Literal, get_args

from app.i18n import LocalizedError, Msg

ParamType = Literal["string", "integer", "float", "boolean", "object"]
ParamKind = Literal["plain", "secret", "host", "port", "path", "blocked"]


@dataclass(frozen=True)
class ParamSpec:
    """Parámetro de conexión de un motor.

    Attributes:
        kind: ``secret`` (se cifra, nunca se devuelve), ``host`` (pasa por la allowlist), ``path`` (debe estar
            dentro de ``UBW_FILES_DIR``), ``blocked`` (no se admite), ``port`` o ``plain``.
    """

    name: str
    type: ParamType
    required: bool
    default: Any
    options: tuple[str, ...] | None
    description: str
    kind: ParamKind


@dataclass(frozen=True)
class DriverStatus:
    """Driver declarado por util_bbdd y si su módulo está instalado (GAPS G10)."""

    name: str
    installed: bool


@dataclass(frozen=True)
class EngineCapabilities:
    """Matriz de capacidades de util_bbdd (``get_engine_capabilities``, GAPS G5): qué operaciones admite el motor."""

    async_supported: bool
    migrate_source: bool
    migrate_target: bool
    readiness: bool
    documentation: bool
    graphs: bool
    compare: bool
    dump: bool
    dump_constraints: bool
    bulk: bool


@dataclass(frozen=True)
class EngineSummary:
    """Motor en el catálogo."""

    db_type: str
    name: str
    description: str
    version_range: str
    default_port: int | None
    drivers: tuple[DriverStatus, ...]
    capabilities: EngineCapabilities


@dataclass(frozen=True)
class EngineDetail(EngineSummary):
    """Ficha completa de un motor."""

    url_docs: str | None
    features: tuple[str, ...]
    driver_package: str | None
    install_command: str | None
    system_requirements: tuple[str, ...]
    params: tuple[ParamSpec, ...]


@cache
def migration_engines() -> tuple[frozenset[str], frozenset[str]]:
    """Motores origen y destino de ``MigrationPlanner`` (API pública desde util_bbdd 4.3.0, GAPS G4)."""
    from util_bbdd.migrate import MigrationPlanner

    return frozenset(MigrationPlanner.supported_sources()), frozenset(MigrationPlanner.supported_targets())


@dataclass(frozen=True)
class TypeChoiceSpec:
    """Tipo origen con alternativas de tipo destino en la migración (``MigrationPlanner.type_choices``, 6.0.0)."""

    source_type: str
    default: str
    alternatives: tuple[str, ...]
    code: str
    reason: str


@cache
def migration_type_choices(source_engine: str, target_engine: str) -> tuple[TypeChoiceSpec, ...]:
    """Elecciones de tipo destino del par (util_bbdd 6.0.0, GAPS G59); vacío si el par no tiene ninguna.

    Raises:
        UnknownEngineError: Par no soportado por ``MigrationPlanner`` (motor desconocido o el mismo en los dos lados).
    """
    from util_bbdd.migrate import MigrationPlanner

    try:
        choices = MigrationPlanner.type_choices(source_engine, target_engine)
    except ValueError:
        raise UnknownEngineError(f"{source_engine} → {target_engine}") from None
    return tuple(TypeChoiceSpec(c.source_type, c.default, tuple(c.alternatives), c.code, c.reason) for c in choices)


class UnknownEngineError(LookupError):
    """``db_type`` no soportado por util_bbdd."""


#: Tipo de util_bbdd 8.0.0 → tipo de la web (``enum`` es texto con ``options``).
_TYPES: dict[str, ParamType] = {
    "str": "string",
    "enum": "string",
    "int": "integer",
    "float": "float",
    "bool": "boolean",
    "dict": "object",
}


def _kind(raw: object) -> ParamKind:
    """Clase de un parámetro; una que la web no conoce falla cerrado (``blocked``)."""
    return raw if raw in get_args(ParamKind) else "blocked"  # type: ignore[return-value]


def _params(db_type: str) -> tuple[ParamSpec, ...]:
    from util_bbdd.connection import get_connection_spec

    spec = get_connection_spec(db_type, locale="es")
    return tuple(
        ParamSpec(
            name=p.name,
            type=_TYPES.get(p.type, "string"),
            required=p.required,
            default=p.default,
            options=tuple(o.value for o in p.options) or None,
            description=p.help,
            kind=_kind(p.kind),
        )
        for p in spec.params
    )


def _capabilities(db_type: str) -> EngineCapabilities:
    from util_bbdd.connection import get_engine_capabilities

    caps = get_engine_capabilities(db_type)  # None para un motor desconocido: sin capacidades
    return EngineCapabilities(**{f.name: bool(getattr(caps, f.name, False)) for f in fields(EngineCapabilities)})


def _raw_info(db_type: str) -> dict[str, Any]:
    from util_bbdd import SyncDatabaseManager

    if db_type not in SyncDatabaseManager.get_supported_db_types():
        raise UnknownEngineError(db_type)
    return dict(SyncDatabaseManager.get_db_type_info_static(db_type))


@cache
def engine_detail(db_type: str) -> EngineDetail:
    """Ficha completa de ``db_type`` (cacheada: depende solo de la versión instalada).

    Raises:
        UnknownEngineError: Motor no soportado.
    """
    from util_bbdd.connection import get_driver_status

    info = _raw_info(db_type)
    default_driver = info.get("default_driver")
    driver_info: dict[str, Any] = default_driver if isinstance(default_driver, dict) else {}
    drivers = tuple(DriverStatus(name=d.name, installed=d.installed) for d in get_driver_status(db_type))
    port = info.get("default_port")
    return EngineDetail(
        db_type=db_type,
        name=str(info.get("name", db_type)),
        description=str(info.get("description", "")),
        version_range=str(info.get("version_range", "")),
        default_port=port if isinstance(port, int) and port > 0 else None,
        drivers=drivers,
        capabilities=_capabilities(db_type),
        url_docs=info.get("url_docs"),
        features=tuple(str(f) for f in info.get("supported_features", [])),
        driver_package=driver_info.get("pip_package"),
        install_command=driver_info.get("install_command"),
        system_requirements=tuple(str(r) for r in driver_info.get("system_requirements", [])),
        params=_params(db_type),
    )


def list_engines() -> list[EngineDetail]:
    """Todos los motores soportados, en el orden de util_bbdd."""
    from util_bbdd import SyncDatabaseManager

    return [engine_detail(db_type) for db_type in SyncDatabaseManager.get_supported_db_types()]


class InvalidParamsError(LocalizedError, ValueError):
    """``build_conn_params`` rechaza los parámetros (faltan requeridos o combinación no válida); ``msg`` lleva el
    texto de util_bbdd como parámetro (``reason``)."""


def build_params(db_type: str, params: dict[str, Any]) -> dict[str, Any]:
    """``conn_params`` para ``SyncDatabaseManager``, normalizados por util_bbdd.

    Desde util_bbdd 8.0.0 ``build_conn_params`` valida contra ``get_connection_spec`` (GAPS G78): un nombre de 7.x
    lanza ``InvalidArgumentError`` (``CONNECTION_PARAM_RENAMED``), que es ``ValueError``.

    Raises:
        InvalidParamsError: Con el mensaje de util_bbdd (no contiene secretos: solo nombres de parámetros).
    """
    from util_bbdd.connection.builder import build_conn_params

    try:
        return dict(build_conn_params(db_type, **params))
    except ValueError as exc:
        raise InvalidParamsError(Msg("integrations.invalid_conn_params", reason=str(exc))) from None
