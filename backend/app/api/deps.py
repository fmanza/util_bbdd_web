"""Dependencias comunes de los routers: BD, ajustes, sesión actual, permisos del rol (ADR-014) y CSRF (ADR-003)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated, Any, Final

from fastapi import Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.core.middleware import SESSION_COOKIES, TOKEN_FAILURES, client_ip, session_key
from app.core.ratelimit import RateLimitRules, SlidingWindowLimiter
from app.core.security import bearer_api_token, session_csrf_token, tokens_match
from app.db.models import ApiToken, User, UserSession
from app.db.session import get_session
from app.domain.admin_settings import effective
from app.domain.identity.audit import RequestContext
from app.domain.identity.permissions import Permission
from app.domain.identity.sessions import resolve_session
from app.domain.identity.tokens import TokenScope, resolve_token
from app.i18n import Msg

SESSION_COOKIE = "ubw_session"
CSRF_COOKIE = "ubw_csrf"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def session_cookie(settings: Settings) -> str:
    """Nombre de la cookie de sesión: ``__Host-ubw_session`` con TLS, ``ubw_session`` en ``development``."""
    return settings.cookie_prefix + SESSION_COOKIE


def csrf_cookie(settings: Settings) -> str:
    """Nombre de la cookie CSRF: ``__Host-ubw_csrf`` con TLS, ``ubw_csrf`` en ``development``."""
    return settings.cookie_prefix + CSRF_COOKIE


DbSession = Annotated[Session, Depends(get_session)]
#: Ajustes de las variables ``UBW_*`` sin los cambios de los admins: solo para las pantallas que administran esos
#: cambios (necesitan el valor por defecto) y para lo que no depende de ellos (nombres de cookie, CSRF).
RawSettingsDep = Annotated[Settings, Depends(get_settings)]


def effective_settings_dep(request: Request, db: DbSession, settings: RawSettingsDep) -> Settings:
    """Ajustes con los cambios de los admins (ADR-018); FastAPI los calcula una vez por petición.

    De paso actualiza las reglas del rate limiting del middleware (``app.state.rate_limit_rules``): así un cambio de los
    límites de peticiones llega a cada proceso de la API sin otra consulta a ``app_settings``.
    """
    current = effective(db, settings)
    rules: RateLimitRules | None = getattr(request.app.state, "rate_limit_rules", None)
    if rules is not None:
        rules.update(current)
    return current


#: Ajustes efectivos: los de las variables con los cambios que los admins hicieron desde la web.
SettingsDep = Annotated[Settings, Depends(effective_settings_dep)]


_TOKEN_SCOPE: Final = "__ubw_token_scope__"  # noqa: S105 (atributo del endpoint)


class InvalidApiTokenError(AppError):
    """Token de API inexistente, caducado, revocado, de un usuario desactivado o sin ``tokens.use``."""

    status = 401


class ApiTokenNotAllowedError(AppError):
    """La ruta no admite tokens de API, o el token no tiene el ámbito que exige."""

    status = 403


class AmbiguousAuthError(AppError):
    """La petición lleva a la vez cookie de sesión y token de API."""

    status = 400


def allow_token[F: Callable[..., Any]](scope: TokenScope) -> Callable[[F], F]:
    """Marca un endpoint como accesible con un token de API que tenga ``scope`` (M4).

    Sin la marca, la ruta rechaza los tokens: una ruta nueva nace cerrada. ``tests/api/test_tokens.py`` fija la lista.
    """

    def mark(endpoint: F) -> F:
        setattr(endpoint, _TOKEN_SCOPE, scope)
        return endpoint

    return mark


def api_token(request: Request, db: DbSession) -> ApiToken | None:
    """Token de API de la petición, ya validado para la ruta; ``None`` si no lleva ninguno.

    Raises:
        AmbiguousAuthError: 400 si además hay cookie de sesión.
        InvalidApiTokenError: 401 si no es válido (cuenta para el límite de su IP).
        ApiTokenNotAllowedError: 403 si la ruta no admite tokens o le falta el ámbito.
    """
    secret = bearer_api_token(request.headers.get("authorization"))
    if secret is None:
        return None
    if any(name in request.cookies for name in SESSION_COOKIES):
        raise AmbiguousAuthError(Msg("api.ambiguous_auth"))
    token = resolve_token(db, secret)
    if token is None:
        if get_settings().rate_limit_enabled:  # sin rate limiting nadie limpia el contador
            limiter: SlidingWindowLimiter = request.app.state.limiter
            limiter.record(TOKEN_FAILURES + client_ip(request.scope))
        raise InvalidApiTokenError(Msg("api.invalid_token"))
    scope: TokenScope | None = getattr(request.scope.get("endpoint"), _TOKEN_SCOPE, None)
    if scope is None:
        raise ApiTokenNotAllowedError(Msg("api.token_not_allowed"))
    if scope not in token.scopes:
        raise ApiTokenNotAllowedError(Msg("api.token_scope", scope=scope))
    return token


ApiTokenDep = Annotated[ApiToken | None, Depends(api_token)]


def request_context(request: Request, token: ApiTokenDep) -> RequestContext:
    """IP y ``User-Agent`` de la petición y, si llegó con token de API, su prefijo (para la auditoría)."""
    return RequestContext(
        ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        api_token=token.prefix if token is not None else None,
    )


Context = Annotated[RequestContext, Depends(request_context)]


class NotAuthenticatedError(AppError):
    """Sin cookie de sesión o con una sesión caducada o revocada."""

    status = 401


class PermissionDeniedError(AppError):
    """El rol del usuario no tiene ninguno de los permisos que exige la ruta (ADR-014)."""

    status = 403


class InvalidCsrfTokenError(AppError):
    """Falta la cabecera ``X-CSRF-Token`` o no coincide con la cookie y la sesión."""

    status = 403


def _resolve(request: Request, db: Session, settings: Settings, *, touch: bool) -> UserSession:
    cookie = request.cookies.get(session_cookie(settings))
    session = resolve_session(db, cookie, settings, touch=touch) if cookie else None
    if cookie is None or session is None:
        raise NotAuthenticatedError()
    if settings.rate_limit_enabled:  # desde ahora cuenta por sesión y no por IP
        limiter: SlidingWindowLimiter = request.app.state.limiter
        limiter.trust(session_key(cookie))
    return session


def current_session(request: Request, db: DbSession, settings: SettingsDep) -> UserSession:
    """Sesión válida de la cookie ``ubw_session``.

    Raises:
        NotAuthenticatedError: 401 si no hay cookie o la sesión no es válida.
    """
    return _resolve(request, db, settings, touch=True)


CurrentSession = Annotated[UserSession, Depends(current_session)]


def passive_session(request: Request, db: DbSession, settings: SettingsDep) -> UserSession:
    """Como :func:`current_session`, pero sin contar como actividad (no renueva ``last_seen_at``).

    Para las consultas que la interfaz hace sola cada poco (recuento de notificaciones, M5): si renovaran la sesión,
    una pestaña abierta la mantendría viva para siempre y anularía el cierre por inactividad.

    Raises:
        NotAuthenticatedError: 401 si no hay cookie o la sesión no es válida.
    """
    return _resolve(request, db, settings, touch=False)


PassiveSession = Annotated[UserSession, Depends(passive_session)]


def current_user(request: Request, db: DbSession, settings: SettingsDep, token: ApiTokenDep) -> User:
    """Usuario de la sesión actual o, en las rutas marcadas con :func:`allow_token`, del token de API.

    Raises:
        NotAuthenticatedError: 401 sin ninguna de las dos.
    """
    return token.user if token is not None else current_session(request, db, settings).user


CurrentUser = Annotated[User, Depends(current_user)]


def require_permission(*permissions: Permission) -> Callable[[User], User]:
    """Dependencia: usuario actual cuyo rol tiene **alguno** de ``permissions`` (ADR-014).

    Raises:
        PermissionDeniedError: 403 si no tiene ninguno.
    """

    def dependency(user: CurrentUser) -> User:
        if not any(user.can(permission) for permission in permissions):
            raise PermissionDeniedError()
        return user

    return dependency


UserManager = Annotated[User, Depends(require_permission("users.manage"))]
RoleManager = Annotated[User, Depends(require_permission("roles.manage"))]
#: Ver los roles: quien los gestiona y quien asigna roles a usuarios.
RoleReader = Annotated[User, Depends(require_permission("roles.manage", "users.manage"))]
SessionManager = Annotated[User, Depends(require_permission("sessions.manage"))]
AuditReader = Annotated[User, Depends(require_permission("audit.read"))]
TemplateManager = Annotated[User, Depends(require_permission("templates.manage"))]
QueryManager = Annotated[User, Depends(require_permission("queries.manage"))]
AllowlistManager = Annotated[User, Depends(require_permission("allowlist.manage"))]
StorageManager = Annotated[User, Depends(require_permission("storage.manage"))]
RunsAdmin = Annotated[User, Depends(require_permission("runs.admin"))]


def csrf_protect(request: Request, settings: RawSettingsDep, token: ApiTokenDep) -> None:
    """Doble envío firmado en métodos no seguros.

    La cabecera ``X-CSRF-Token`` debe coincidir con la cookie ``ubw_csrf``; con sesión, además, con
    ``HMAC(clave, token_de_sesión)``. Con un token de API válido no hace falta: un navegador no envía esa cabecera por
    su cuenta desde otro origen.

    Raises:
        InvalidCsrfTokenError: 403 si falta o no coincide.
    """
    if token is not None or request.method in SAFE_METHODS:
        return
    header = request.headers.get(CSRF_HEADER, "")
    cookie = request.cookies.get(csrf_cookie(settings), "")
    if not header or not cookie or not tokens_match(header, cookie):
        raise InvalidCsrfTokenError()
    session_token = request.cookies.get(session_cookie(settings))
    if session_token and not tokens_match(header, session_csrf_token(settings, session_token)):
        raise InvalidCsrfTokenError()


def set_auth_cookies(response: Response, settings: Settings, session_token: str) -> str:
    """Pone ``ubw_session`` (``HttpOnly``) y ``ubw_csrf`` (legible por la SPA); devuelve el token CSRF."""
    max_age = settings.session_absolute_hours * 3600
    csrf = session_csrf_token(settings, session_token)
    response.set_cookie(
        session_cookie(settings),
        session_token,
        max_age=max_age,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )
    set_csrf_cookie(response, settings, csrf, max_age=max_age)
    return csrf


def set_csrf_cookie(response: Response, settings: Settings, token: str, *, max_age: int | None = None) -> None:
    """Cookie ``ubw_csrf`` sin ``HttpOnly`` para que la SPA la copie en la cabecera."""
    response.set_cookie(
        csrf_cookie(settings),
        token,
        max_age=max_age,
        path="/",
        secure=settings.cookie_secure,
        httponly=False,
        samesite="lax",
    )


def clear_auth_cookies(response: Response, settings: Settings) -> None:
    """Borra las cookies de sesión y CSRF."""
    for name, httponly in ((session_cookie(settings), True), (csrf_cookie(settings), False)):
        response.delete_cookie(name, path="/", secure=settings.cookie_secure, httponly=httponly, samesite="lax")
