"""Dependências do FastAPI para proteger rotas.

Uso:  `user: User = Depends(get_current_user)`

- Lê o cookie de sessão e valida no banco.
- Em métodos que alteram dados (POST/PUT/PATCH/DELETE) exige o header
  `X-CSRF-Token` igual ao token da sessão. Como o cookie é SameSite=Lax e o
  token só é entregue ao próprio front (via resposta JSON), um site de terceiros
  não consegue forjar a requisição.
- Na Fase 3 entra a autenticação por API Key (Bearer), que dispensa CSRF.
"""

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.core.security import tokens_match
from app.modules.auth import service
from app.modules.auth.models import User, UserSession

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "X-CSRF-Token"


async def get_current_session(request: Request, db: AsyncSession = Depends(get_db)) -> UserSession:
    token = request.cookies.get(get_settings().session_cookie_name)
    session = await service.get_valid_session(db, token) if token else None
    if session is None:
        raise AppError(401, "not_authenticated", "Sessão expirada. Faça login novamente.")

    if request.method not in SAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not tokens_match(sent, session.csrf_token):
            raise AppError(
                403, "csrf_failed", "Falha de verificação de segurança. Recarregue a página."
            )
    return session


async def get_current_user(session: UserSession = Depends(get_current_session)) -> User:
    return session.user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise AppError(403, "forbidden", "Apenas administradores podem fazer isso.")
    return user
