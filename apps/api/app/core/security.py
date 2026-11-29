"""Primitivas de segurança: hash de senha (argon2) e tokens opacos."""

import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()

# Hash "de mentira" para gastar o mesmo tempo quando o e-mail não existe,
# evitando descobrir por tempo de resposta quais e-mails estão cadastrados.
_DUMMY_HASH = _hasher.hash("senha-que-nao-existe")

MIN_PASSWORD_LENGTH = 10


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def generate_token(nbytes: int = 32) -> str:
    """Token aleatório para URL (sessões, CSRF e, depois, API Keys)."""
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    """Guardamos só o SHA-256 do token de sessão: se o banco vazar, as sessões não vazam."""
    return hashlib.sha256(token.encode()).hexdigest()


def tokens_match(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())
