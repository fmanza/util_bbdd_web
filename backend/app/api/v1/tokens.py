"""Tokens de API personales (M4, ADR-003): ``/api/v1/auth/me/tokens`` (los propios) y ``/api/v1/admin/tokens``.

Ninguna de estas rutas admite un token: hace falta una sesión, así que un token filtrado no puede crear otros.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.deps import Context, CurrentUser, DbSession, SessionManager, SettingsDep, require_permission
from app.api.v1.auth import limit_password_failures
from app.api.v1.schemas import MAX_PAGE_SIZE
from app.api.v1.schemas_tokens import AdminTokenOut, AdminTokenPage, TokenCreate, TokenCreated, TokenList, TokenOut
from app.db.models import User
from app.domain.identity import tokens

router = APIRouter(prefix="/auth/me/tokens", tags=["tokens"])
admin_router = APIRouter(prefix="/admin/tokens", tags=["tokens"])

TokenUser = Annotated[User, Depends(require_permission("tokens.use"))]

_401: dict[int | str, dict[str, Any]] = {401: {"description": "No autenticado"}}
_403: dict[int | str, dict[str, Any]] = {403: {"description": "Sin el permiso o token CSRF no válido"}}
_404: dict[int | str, dict[str, Any]] = {404: {"description": "No existe"}}


@router.get("", response_model=TokenList, summary="Mis tokens de API", responses=_401)
def list_tokens(user: CurrentUser, db: DbSession) -> TokenList:
    """Los propios, sin el secreto; también los caducados, hasta que se quiten."""
    return TokenList(
        items=[TokenOut.model_validate(t) for t in tokens.list_own(db, user)],
        max_tokens=tokens.MAX_TOKENS,
        max_days=tokens.MAX_DAYS,
    )


@router.post(
    "", response_model=TokenCreated, status_code=status.HTTP_201_CREATED, summary="Crear token de API",
    responses={
        400: {"description": "Contraseña incorrecta"}, **_401, **_403,
        409: {"description": "Ya tienes el máximo de tokens vigentes"},
        429: {"description": "Demasiadas contraseñas incorrectas desde esta IP (``Retry-After``)"},
    },
)  # fmt: skip
def create_token(
    body: TokenCreate, request: Request, user: TokenUser, db: DbSession, settings: SettingsDep, ctx: Context
) -> TokenCreated:
    """Crea un token (permiso ``tokens.use``). ``token`` solo se devuelve aquí: después no se puede recuperar.

    Pide la contraseña; los fallos cuentan con los del inicio de sesión para el límite de la IP.
    """
    with limit_password_failures(request, settings):
        tokens.check_password(db, user, body.current_password.get_secret_value(), ctx=ctx)
    issued = tokens.create_token(
        db, user, name=body.name, scopes=body.scopes, days=body.expires_in_days, ctx=ctx
    )  # fmt: skip
    return TokenCreated(**TokenOut.model_validate(issued.token).model_dump(), token=issued.secret)


@router.delete(
    "/{token_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Revocar un token propio",
    responses={**_401, **_403, **_404},
)  # fmt: skip
def revoke_token(token_id: int, user: CurrentUser, db: DbSession, ctx: Context) -> None:
    """Deja de valer de inmediato."""
    tokens.revoke_token(db, token_id, actor=user, ctx=ctx, own=True)


@admin_router.get(
    "", response_model=AdminTokenPage, summary="Tokens de API de todos los usuarios", responses={**_401, **_403}
)
def list_all_tokens(
    _: SessionManager,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=100, description="Usuario, nombre o prefijo")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AdminTokenPage:
    """Más recientes primero, sin el secreto (permiso ``sessions.manage``)."""
    rows, total = tokens.list_all(db, q=q, limit=limit, offset=offset)
    items = [
        AdminTokenOut(**TokenOut.model_validate(t).model_dump(), user_id=t.user_id, username=t.user.username)
        for t in rows
    ]
    return AdminTokenPage(items=items, total=total)


@admin_router.delete(
    "/{token_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revocar un token",
    responses={**_401, **_403, **_404},
)
def revoke_any_token(token_id: int, admin: SessionManager, db: DbSession, ctx: Context) -> None:
    """Revoca el token de cualquier usuario (permiso ``sessions.manage``)."""
    tokens.revoke_token(db, token_id, actor=admin, ctx=ctx, own=False)
