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
from typing import Any, Literal, cast, get_args

from app.i18n import LocalizedError, Msg

ParamType = Literal["string", "integer", "float", "boolean", "object"]
ParamKind = Literal["plain", "secret", "host", "port", "path", "blocked"]
ParamLevel = Literal["basic", "advanced"]
RuleKind = Literal["one_of", "requires", "applies_when"]
Lang = Literal["es", "en"]


@dataclass(frozen=True)
class ParamOption:
    """Valor admitido de un parámetro, con su etiqueta en el idioma pedido."""

    value: str
    label: str


@dataclass(frozen=True)
class ParamSpec:
    """Parámetro de conexión de un motor.

    Attributes:
        kind: ``secret`` (se cifra, nunca se devuelve), ``host`` (pasa por la allowlist), ``path`` (debe estar
            dentro de ``UBW_FILES_DIR``), ``blocked`` (no se admite), ``port`` o ``plain``.
    """

    name: str
    group: str
    level: ParamLevel
    type: ParamType
    required: bool
    default: Any
    options: tuple[ParamOption, ...] | None
    unit: str | None
    min: float | None
    max: float | None
    kind: ParamKind
    label: str
    help: str


@dataclass(frozen=True)
class ParamGroup:
    """Grupo de parámetros del formulario (``target``, ``auth``, ``tls``…), en el orden de util_bbdd."""

    code: str
    label: str


@dataclass(frozen=True)
class ParamRule:
    """Regla entre parámetros de util_bbdd (``one_of``, ``requires``, ``applies_when``; ver ``ParamRule`` de 8.0.0)."""

    kind: RuleKind
    params: tuple[str, ...]
    when: dict[str, Any]
    values: tuple[str, ...]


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
    groups: tuple[ParamGroup, ...]
    params: tuple[ParamSpec, ...]
    rules: tuple[ParamRule, ...]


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
    #: util_bbdd 9.1.0: versión mínima del motor destino de cada alternativa (``None``: cualquiera), en su orden
    min_version: tuple[str | None, ...] = ()
    #: util_bbdd 9.1.0: conversión de valores que aplica ``BulkCrud`` al copiar los datos, por alternativa
    value_adapters: tuple[str | None, ...] = ()


@cache
def migration_type_choices(
    source_engine: str,
    target_engine: str,
    target_version: str | None = None,
    oracle_max_string_size: int | None = None,
) -> tuple[TypeChoiceSpec, ...]:
    """Elecciones de tipo destino del par (util_bbdd 6.0.0, GAPS G59); vacío si el par no tiene ninguna.

    Con ``target_version`` (util_bbdd 9.1.0), solo las alternativas que esa versión del motor destino tiene. Con
    ``oracle_max_string_size`` (util_bbdd 9.2.0, W-4 de la ola 16) y destino Oracle: con ``4000`` se quitan las
    alternativas que exigen ``MAX_STRING_SIZE=EXTENDED`` y las claves de texto desbordado no aplican con ``32767``.

    Raises:
        UnknownEngineError: Par no soportado por ``MigrationPlanner`` (motor desconocido o el mismo en los dos lados).
    """
    from util_bbdd.migrate import MigrationPlanner

    try:
        choices = MigrationPlanner.type_choices(
            source_engine,
            target_engine,
            target_version=target_version,
            oracle_max_string_size=cast(Any, oracle_max_string_size),
        )
    except ValueError:
        raise UnknownEngineError(f"{source_engine} → {target_engine}") from None
    return tuple(
        TypeChoiceSpec(
            c.source_type,
            c.default,
            tuple(c.alternatives),
            c.code,
            c.reason,
            min_version=tuple(c.min_version),
            value_adapters=tuple(c.value_adapters),
        )
        for c in choices
    )


@dataclass(frozen=True)
class FallbackChoice:
    """Valor de ``number_fallback``/``numeric_fallback`` y el tipo que emite el motor destino (util_bbdd 9.1.0)."""

    value: str
    target_type: str


@dataclass(frozen=True)
class FallbackChoices:
    """Tipo real de cada valor de ``number_fallback`` y ``numeric_fallback`` en un destino, el por defecto primero."""

    number_fallback: tuple[FallbackChoice, ...]
    numeric_fallback: tuple[FallbackChoice, ...]


@cache
def migration_fallback_choices(target_engine: str) -> FallbackChoices:
    """``MigrationPlanner.number_fallback_choices``/``numeric_fallback_choices`` (util_bbdd 9.1.0, W-2 de la ola 16).

    Con MariaDB, ``NUMERIC`` es ``DECIMAL(65,30)``; con PostgreSQL, ``NUMERIC``.

    Raises:
        UnknownEngineError: ``target_engine`` no es destino de ``MigrationPlanner``.
    """
    from util_bbdd.migrate import MigrationPlanner

    if target_engine not in MigrationPlanner.supported_targets():
        raise UnknownEngineError(target_engine)
    return FallbackChoices(
        number_fallback=tuple(
            FallbackChoice(v, t) for v, t in MigrationPlanner.number_fallback_choices(target_engine).items()
        ),
        numeric_fallback=tuple(
            FallbackChoice(v, t) for v, t in MigrationPlanner.numeric_fallback_choices(target_engine).items()
        ),
    )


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
    return cast(ParamKind, raw) if raw in get_args(ParamKind) else "blocked"


def _connection_spec(
    db_type: str, lang: Lang
) -> tuple[tuple[ParamGroup, ...], tuple[ParamSpec, ...], tuple[ParamRule, ...]]:
    from util_bbdd.connection import get_connection_spec

    spec = get_connection_spec(db_type, locale=lang)
    groups = tuple(ParamGroup(code=g.code, label=g.label) for g in spec.groups)
    params = tuple(
        ParamSpec(
            name=p.name,
            group=p.group,
            level=p.level,
            type=_TYPES.get(p.type, "string"),
            required=p.required,
            default=p.default,
            options=tuple(ParamOption(value=o.value, label=o.label) for o in p.options) or None,
            unit=p.unit,
            min=p.min,
            max=p.max,
            kind=_kind(p.kind),
            label=p.label,
            help=p.help,
        )
        for p in spec.params
    )
    rules = tuple(ParamRule(kind=r.kind, params=r.params, when=dict(r.when), values=r.values) for r in spec.rules)
    return groups, params, rules


def legacy_param(db_type: str, name: str) -> str | None:
    """Si ``name`` es un nombre de util_bbdd 7.x: su nombre en 8.0.0, o ``""`` si se retiró sin sustituto."""
    from util_bbdd.connection.migrate_params import is_removed, renamed_to

    if is_removed(db_type, name):
        return ""
    return renamed_to(db_type, name)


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
def engine_detail(db_type: str, lang: Lang = "es") -> EngineDetail:
    """Ficha completa de ``db_type`` con los textos de los parámetros en ``lang`` (cacheada: depende solo de la versión
    instalada).

    Raises:
        UnknownEngineError: Motor no soportado.
    """
    from util_bbdd.connection import get_driver_status

    info = _raw_info(db_type)
    default_driver = info.get("default_driver")
    driver_info: dict[str, Any] = default_driver if isinstance(default_driver, dict) else {}
    drivers = tuple(DriverStatus(name=d.name, installed=d.installed) for d in get_driver_status(db_type))
    port = info.get("default_port")
    groups, params, rules = _connection_spec(db_type, lang)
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
        groups=groups,
        params=params,
        rules=rules,
    )


@dataclass(frozen=True)
class ReadinessCheck:
    """Comprobación del readiness tal como la describe ``readiness_catalog`` (util_bbdd 8.0.0, G82)."""

    id: str
    param: str
    category: str
    purposes: tuple[str, ...]
    dynamic: bool
    privilege: str | None
    min_version: str | None
    what: str
    why: str


@cache
def readiness_checks(db_type: str, lang: Lang = "es") -> tuple[ReadinessCheck, ...]:
    """Comprobaciones del readiness de ``db_type`` con sus textos en ``lang``; no conecta (cacheadas).

    Raises:
        UnknownEngineError: Motor no soportado.
    """
    from util_bbdd.connection import readiness_catalog

    _raw_info(db_type)  # UnknownEngineError para un motor desconocido
    return tuple(
        ReadinessCheck(
            id=c.id,
            param=c.param,
            category=c.category,
            purposes=tuple(sorted(c.purposes)),
            dynamic=c.dynamic,
            privilege=c.privilege,
            min_version=c.min_version,
            what=c.what,
            why=c.why,
        )
        for c in readiness_catalog(db_type, locale=lang)
    )


def list_engines(lang: Lang = "es") -> list[EngineDetail]:
    """Todos los motores soportados, en el orden de util_bbdd."""
    from util_bbdd import SyncDatabaseManager

    return [engine_detail(db_type, lang) for db_type in SyncDatabaseManager.get_supported_db_types()]


class InvalidParamsError(LocalizedError, ValueError):
    """``build_conn_params`` rechaza los parámetros (faltan requeridos o combinación no válida); ``msg`` lleva el
    texto de util_bbdd como parámetro (``reason``). ``field``: el parámetro que hay que corregir, si se sabe."""

    def __init__(self, msg: Msg, *, field: str | None = None) -> None:
        super().__init__(msg)
        self.field = field


def _tls_files_error(params: dict[str, Any]) -> InvalidParamsError:
    """``CONNECTION_TLS_FILES_UNUSED`` (util_bbdd 11.0.0) en el idioma del usuario y con el campo que lo arregla."""
    files, mode = list(params.get("files", ())), str(params.get("mode", ""))
    if files == ["tls_key"] and mode != "disable":
        return InvalidParamsError(Msg("connections.tls_key_without_cert"), field="tls_cert")
    names = ", ".join(f"«{name}»" for name in files)
    return InvalidParamsError(Msg("connections.tls_files_unused", files=names, mode=mode), field="tls_mode")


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
        if getattr(exc, "code", None) == "CONNECTION_TLS_FILES_UNUSED":
            raise _tls_files_error(dict(getattr(exc, "params", None) or {})) from None
        raise InvalidParamsError(Msg("integrations.invalid_conn_params", reason=str(exc))) from None


def target_fingerprint(db_type: str, conn_params: dict[str, Any]) -> str:
    """Huella de la base a la que va una conexión (motor, servidor, puerto y base; util_bbdd 9.5.0), sin conectar.

    Dos conexiones a la misma base con distinto usuario dan la misma. Compara parámetros: dos nombres del mismo servidor
    dan huellas distintas.
    """
    from util_bbdd.connection import target_identity

    return target_identity(db_type, conn_params).fingerprint()
