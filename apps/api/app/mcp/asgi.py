"""Porta de entrada do /mcp: valida a API Key, aplica rate limit e chama o servidor MCP."""

import json
import logging
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from app.core.db import get_db
from app.core.rate_limit import SlidingWindowLimiter
from app.mcp.context import Caller, current_caller
from app.modules.api_keys import service as api_keys_service

logger = logging.getLogger("app.mcp")

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

RATE_LIMIT_PER_MINUTE = 120


class MCPAuthApp:
    def __init__(self, inner: ASGIApp) -> None:
        self.inner = inner
        self.limiter = SlidingWindowLimiter(RATE_LIMIT_PER_MINUTE, 60)

    async def _reject(self, send: Send, status: int, code: str, message: str) -> None:
        body = json.dumps({"code": code, "message": message}, ensure_ascii=False).encode()
        headers = [(b"content-type", b"application/json")]
        if status == 401:
            headers.append((b"www-authenticate", b'Bearer realm="crm"'))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": body})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.inner(scope, receive, send)
            return
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        scheme, _, token = headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            await self._reject(send, 401, "not_authenticated", "Envie a API Key do CRM (Bearer).")
            return

        # Mesma fábrica de sessões das rotas (os testes sobrescrevem get_db no FastAPI).
        app = scope.get("app")
        overrides = getattr(app, "dependency_overrides", {}) if app is not None else {}
        provider = overrides.get(get_db, get_db)
        agen = provider()
        db = await agen.__anext__()
        try:
            found = await api_keys_service.authenticate(db, token.strip())
        finally:
            await agen.aclose()
        if found is None:
            await self._reject(send, 401, "invalid_api_key", "API Key inválida ou revogada.")
            return
        api_key, user = found

        key = f"mcp:{api_key.id}"
        if self.limiter.is_blocked(key):
            await self._reject(send, 429, "rate_limited", "Muitas chamadas MCP. Aguarde um pouco.")
            return
        self.limiter.hit(key)

        token_var = current_caller.set(
            Caller(
                user_id=user.id,
                api_key_id=api_key.id,
                scopes=tuple(api_key.scopes or ()),
                db_provider=provider,
            )
        )
        try:
            await self.inner(scope, receive, send)
        finally:
            current_caller.reset(token_var)
