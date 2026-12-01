"""Dependências do FastAPI para proteger rotas.

Uso:  `user: User = Depends(get_current_user)`

Duas formas de autenticar:
- **Navegador**: cookie de sessão validado no banco. Em métodos que alteram dados
  (POST/PUT/PATCH/DELETE) exige o header `X-CSRF-Token` igual ao token da sessão. Como o
  cookie é SameSite=Lax e o token só é entregue ao próprio front (via resposta JSON), um
  site de terceiros não consegue forjar a requisição.
- **n8n, scripts, MCP**: `Authorization: Bearer crm_...` (API Key). Não usa cookie, então
  não precisa de CSRF. Chaves só com escopo `read` não podem alterar dados.

Rotas sensíveis (gerenciar API Keys e webhooks) usam `require_session_admin`: só um
administrador logado no navegador, nunca uma API Key.
"""

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.core.security import tokens_match
from app.modules.api_keys import service as api_keys_service
from app.modules.auth import service
from app.modules.auth.models import User, UserSession

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "X-CSRF-Token"


def _bearer_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() == "bearer" and value.strip():
        return value.strip()
    return None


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


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    bearer = _bearer_token(request)
    if bearer is not None:
        found = await api_keys_service.authenticate(db, bearer)
        if found is None:
            raise AppError(401, "invalid_api_key", "API Key inválida ou revogada.")
        api_key, user = found
        if request.method not in SAFE_METHODS and "write" not in api_key.scopes:
            raise AppError(403, "insufficient_scope", "Esta API Key só tem permissão de leitura.")
        request.state.api_key_id = api_key.id
        return user
    session = await get_current_session(request, db)
    return session.user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise AppError(403, "forbidden", "Apenas administradores podem fazer isso.")
    return user


async def require_session_admin(session: UserSession = Depends(get_current_session)) -> User:
    if session.user.role != "admin":
        raise AppError(403, "forbidden", "Apenas administradores podem fazer isso.")
    return session.user
