"""Hash Argon2id de contraseñas (pwdlib) y política mínima (ADR-003)."""

from __future__ import annotations

import gzip
import secrets
from functools import lru_cache
from pathlib import Path

from pwdlib import PasswordHash
from pwdlib.exceptions import HashVerificationError, UnknownHashError
from pwdlib.hashers.argon2 import Argon2Hasher

from app.domain.identity.errors import PasswordPolicyError
from app.i18n import Msg

MAX_PASSWORD_LENGTH = 128  # acota el coste de Argon2 ante entradas enormes

_HASHER = PasswordHash((Argon2Hasher(),))
_COMMON_FILE = Path(__file__).with_name("data") / "common_passwords.txt.gz"
#: Términos del propio producto que tampoco valen como contraseña (además de la lista de comunes).
_PRODUCT_WORDS = frozenset({"util_bbdd", "utilbbdd", "util_bbdd_web", "utilbbddweb"})


@lru_cache(maxsize=1)
def _common_passwords() -> frozenset[str]:
    """Contraseñas comunes (lista del NCSC vía SecLists, ``data/README.md``), en minúsculas."""
    with gzip.open(_COMMON_FILE, "rt", encoding="utf-8") as handle:
        return frozenset(line.rstrip("\n") for line in handle if line.strip())


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return _HASHER.hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    """Hash Argon2id con sal aleatoria."""
    return _HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> tuple[bool, str | None]:
    """Verifica ``password``.

    Returns:
        ``(válida, hash_nuevo)``; ``hash_nuevo`` no es ``None`` si los parámetros de Argon2 han cambiado y conviene
        guardar el hash recalculado. Un hash guardado mal formado o desconocido cuenta como contraseña no válida
        (pwdlib lanza ``HashVerificationError`` desde la 0.4 y ``UnknownHashError``) y no como error 500.
    """
    try:
        return _HASHER.verify_and_update(password, password_hash)
    except HashVerificationError, UnknownHashError:
        return False, None


def burn_verification(password: str) -> None:
    """Verifica contra un hash ficticio para que un usuario inexistente tarde lo mismo que uno real."""
    _HASHER.verify(password, _dummy_hash())


def check_policy(password: str, *, username: str, min_length: int) -> None:
    """Valida la política de contraseñas.

    Raises:
        PasswordPolicyError: Longitud fuera de rango, igual al nombre de usuario o demasiado común (ASVS 2.1.7).
    """
    if len(password) < min_length:
        raise PasswordPolicyError(Msg("identity.password_too_short", min_length=min_length))
    if len(password) > MAX_PASSWORD_LENGTH:
        raise PasswordPolicyError(Msg("identity.password_too_long", max_length=MAX_PASSWORD_LENGTH))
    if password.strip().lower() == username.strip().lower():
        raise PasswordPolicyError(Msg("identity.password_equals_username"))
    lowered = password.lower()
    if lowered in _common_passwords() or lowered in _PRODUCT_WORDS:
        raise PasswordPolicyError(Msg("identity.password_too_common"))
