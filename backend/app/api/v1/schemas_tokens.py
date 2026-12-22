"""Esquemas de los tokens de API personales (M4)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.api.v1.schemas import Password
from app.domain.identity.tokens import MAX_DAYS, TokenScope


class TokenCreate(BaseModel):
    """Token nuevo: nombre, ámbitos y caducidad (obligatoria)."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
    scopes: list[TokenScope] = Field(min_length=1, max_length=8, description="A qué da acceso")
    expires_in_days: int = Field(ge=1, le=MAX_DAYS)
    current_password: Password = Field(description="La del usuario: una sesión abierta no basta para crear un token")


class TokenOut(BaseModel):
    """Token sin su secreto: ``prefix`` son los 8 primeros caracteres tras ``ubw_pat_``."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    prefix: str
    scopes: list[TokenScope]
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None


class TokenCreated(TokenOut):
    """Token recién creado, con el secreto: es la única vez que se devuelve."""

    token: str


class TokenList(BaseModel):
    """Tokens propios y el máximo de vigentes."""

    items: list[TokenOut]
    max_tokens: int
    max_days: int


class AdminTokenOut(TokenOut):
    """Token visto por un administrador, con su dueño."""

    user_id: int
    username: str


class AdminTokenPage(BaseModel):
    """Página de tokens de todos los usuarios."""

    items: list[AdminTokenOut]
    total: int
