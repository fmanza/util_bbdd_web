"""Tokens de API personales (M4, ADR-003): emisión, validación y revocación.

El token en claro solo existe en la respuesta que lo crea. Vale mientras no caduque, no se revoque, su usuario esté
activo y su rol conserve ``tokens.use``; todo se comprueba en cada petición. A qué rutas llega lo deciden los ámbitos y
la marca ``allow_token`` de cada endpoint (:mod:`app.api.deps`): las demás lo rechazan.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final, Literal, get_args

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.security import API_TOKEN_PREFIX, hash_token, new_api_token
from app.db.models import ApiToken, User, utcnow
from app.domain.identity import audit
from app.domain.identity.audit import AuditAction, RequestContext
from app.domain.identity.errors import ApiTokenLimitError, ApiTokenNotFoundError, WrongCurrentPasswordError
from app.domain.identity.passwords import verify_password
from app.domain.identity.sessions import TOUCH_INTERVAL
from app.domain.sorting import like_pattern

TokenScope = Literal["runs:read", "runs:launch"]
SCOPES: Final[tuple[TokenScope, ...]] = get_args(TokenScope)
MAX_TOKENS: Final = 10  # vigentes por usuario (D-7)
MAX_DAYS: Final = 365  # caducidad máxima (D-7)
_VISIBLE: Final = 8


@dataclass(frozen=True)
class IssuedToken:
    """Token recién creado, en claro: se devuelve una vez y no se persiste."""

    secret: str
    token: ApiToken


def check_password(db: Session, user: User, password: str, *, ctx: RequestContext) -> None:
    """Exige la contraseña antes de crear un token.

    El token dura más que la sesión y sobrevive a un cambio de contraseña (D-8): sin esto, quien robara una sesión
    abierta conservaría el acceso hasta un año.

    Raises:
        WrongCurrentPasswordError: No es la suya (queda en la auditoría).
    """
    valid, _ = verify_password(password, user.password_hash)
    if not valid:
        audit.record(
            db, action=AuditAction.TOKEN_CREATE, ctx=ctx, actor_id=user.id, outcome="failure", target_type="user",
            target_id=user.id,
        )  # fmt: skip
        db.commit()
        raise WrongCurrentPasswordError()


def create_token(
    db: Session, user: User, *, name: str, scopes: list[TokenScope], days: int, ctx: RequestContext
) -> IssuedToken:
    """Emite un token para ``user``.

    Raises:
        ApiTokenLimitError: Ya tiene ``MAX_TOKENS`` vigentes.
    """
    now = utcnow()
    secret = new_api_token()
    token = ApiToken(
        user_id=user.id,
        name=name.strip(),
        prefix=secret.removeprefix(API_TOKEN_PREFIX)[:_VISIBLE],
        token_hash=hash_token(secret),
        scopes=[scope for scope in SCOPES if scope in scopes],
        created_at=now,
        expires_at=now + timedelta(days=days),
    )
    # Insertar primero toma el bloqueo de escritura de SQLite: dos altas a la vez no superan el máximo.
    db.add(token)
    db.flush()
    active = db.scalar(select(func.count()).where(ApiToken.user_id == user.id, ApiToken.expires_at > now)) or 0
    if active > MAX_TOKENS:
        db.rollback()
        raise ApiTokenLimitError(MAX_TOKENS)
    audit.record(
        db, action=AuditAction.TOKEN_CREATE, ctx=ctx, actor_id=user.id, target_type="token", target_id=token.id,
        details={"name": token.name, "prefix": token.prefix, "scopes": token.scopes, "days": days},
    )  # fmt: skip
    db.commit()
    return IssuedToken(secret=secret, token=token)


def resolve_token(db: Session, secret: str, *, now: datetime | None = None) -> ApiToken | None:
    """Token vigente para ``secret`` o ``None``; anota su uso como mucho una vez por minuto."""
    now = now or utcnow()
    token = db.scalar(
        select(ApiToken).options(joinedload(ApiToken.user)).where(ApiToken.token_hash == hash_token(secret))
    )
    if token is None or now >= token.expires_at or not token.user.is_active or not token.user.can("tokens.use"):
        return None
    if token.last_used_at is None or now - token.last_used_at >= TOUCH_INTERVAL:
        token.last_used_at = now
        db.commit()
    return token


def list_own(db: Session, user: User) -> list[ApiToken]:
    """Tokens de ``user``, el más reciente primero (también los caducados, hasta que los quite)."""
    return list(db.scalars(select(ApiToken).where(ApiToken.user_id == user.id).order_by(ApiToken.id.desc())))


def list_all(db: Session, *, q: str | None, limit: int, offset: int) -> tuple[list[ApiToken], int]:
    """Tokens de todos los usuarios, el más reciente primero; ``q`` busca en el usuario, el nombre y el prefijo."""
    query = select(ApiToken).join(User, User.id == ApiToken.user_id)
    if q and q.strip():
        pattern = like_pattern(q)
        query = query.where(
            or_(
                func.lower(User.username).like(pattern, escape="\\"),
                func.lower(ApiToken.name).like(pattern, escape="\\"),
                func.lower(ApiToken.prefix).like(pattern, escape="\\"),
            )
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.options(joinedload(ApiToken.user)).order_by(ApiToken.id.desc()).limit(limit).offset(offset)
    ).all()
    return list(rows), total


def revoke_token(db: Session, token_id: int, *, actor: User, ctx: RequestContext, own: bool) -> None:
    """Revoca un token de inmediato; con ``own``, solo si es de ``actor``.

    Raises:
        ApiTokenNotFoundError: No existe o, con ``own``, es de otro usuario.
    """
    token = db.get(ApiToken, token_id)
    if token is None or (own and token.user_id != actor.id):
        raise ApiTokenNotFoundError()
    audit.record(
        db, action=AuditAction.TOKEN_REVOKE, ctx=ctx, actor_id=actor.id, target_type="token", target_id=token.id,
        details={"name": token.name, "prefix": token.prefix, "user_id": token.user_id},
    )  # fmt: skip
    db.delete(token)
    db.commit()


def revoke_user_tokens(db: Session, user_id: int, *, actor_id: int, ctx: RequestContext) -> int:
    """Revoca todos los de un usuario (sin confirmar): al desactivarlo, cambiarle el rol o quitarle ``tokens.use``."""
    result = db.execute(delete(ApiToken).where(ApiToken.user_id == user_id))
    count = int(getattr(result, "rowcount", 0) or 0)
    if count:
        audit.record(
            db, action=AuditAction.TOKEN_REVOKE_ALL, ctx=ctx, actor_id=actor_id, target_type="user",
            target_id=user_id, details={"count": count},
        )  # fmt: skip
    return count
