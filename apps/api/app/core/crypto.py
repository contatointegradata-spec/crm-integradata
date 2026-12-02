"""Criptografia simétrica (Fernet) para segredos de terceiros guardados no banco.

Ex.: o token do System User da Meta. Quem lê o banco não consegue usar o token sem a chave,
que fica só na variável de ambiente `ENCRYPTION_KEY`. Sem ela, a chave é derivada da
`SECRET_KEY` (prático em dev; em produção, defina as duas). Trocar a chave invalida os
segredos gravados: será preciso conectar a Meta de novo.
"""

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AppError


@lru_cache
def _fernet() -> Fernet:
    settings = get_settings()
    key = settings.encryption_key.strip()
    if not key:
        digest = hashlib.sha256(("fernet:" + settings.secret_key).encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    try:
        return Fernet(key.encode())
    except ValueError as exc:
        raise RuntimeError("ENCRYPTION_KEY inválida: gere uma com Fernet.generate_key()") from exc


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as exc:
        raise AppError(
            500,
            "secret_unreadable",
            "Não foi possível ler um segredo salvo (a ENCRYPTION_KEY mudou?). Conecte de novo.",
        ) from exc
