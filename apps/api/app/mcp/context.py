"""Quem está chamando o MCP (preenchido pelo `asgi.MCPAuthApp` a cada requisição)."""

import uuid
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth.models import User


@dataclass(frozen=True)
class Caller:
    user_id: uuid.UUID
    api_key_id: uuid.UUID
    scopes: tuple[str, ...]
    # Fábrica de sessões do banco: a mesma `get_db` do FastAPI (os testes a substituem).
    db_provider: Callable[[], Any]


current_caller: ContextVar[Caller | None] = ContextVar("mcp_caller", default=None)


def caller(*, write: bool = False) -> Caller:
    c = current_caller.get()
    if c is None:
        raise AppError(401, "not_authenticated", "Chamada MCP sem API Key.")
    if write and "write" not in c.scopes:
        raise AppError(403, "insufficient_scope", "Esta API Key só tem permissão de leitura.")
    return c


@asynccontextmanager
async def session(*, write: bool = False) -> AsyncIterator[tuple[AsyncSession, User]]:
    """Abre uma sessão do banco e devolve (db, usuário dono da API Key)."""
    c = caller(write=write)
    agen = c.db_provider()
    db: AsyncSession = await agen.__anext__()
    try:
        user = await db.get(User, c.user_id)
        if user is None or not user.is_active:
            raise AppError(401, "not_authenticated", "Usuário da API Key inativo.")
        yield db, user
    finally:
        await agen.aclose()
