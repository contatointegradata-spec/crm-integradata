"""Foto da Página e do Instagram para a prévia dos anúncios.

A tela não carrega imagens do CDN da Meta direto: navegadores com proteção contra rastreamento
bloqueiam o fbcdn dentro de outro site. O CRM baixa a foto uma vez e serve do próprio domínio,
com cache em memória (as URLs do fbcdn expiram em alguns dias; guardamos por 6 h).
"""

import time
from typing import Any, Literal

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.marketing.service import client_for, get_connection

Kind = Literal["page", "instagram"]
TTL = 6 * 3600
MAX_BYTES = 2 * 1024 * 1024
_cache: dict[tuple[str, str], tuple[float, bytes, str]] = {}
# Os testes trocam por um MockTransport (o fbcdn não é a Graph API).
download_transport: httpx.AsyncBaseTransport | None = None


async def _picture_url(conn: Any, kind: Kind) -> str | None:
    async with client_for(conn) as client:
        if kind == "page":
            res = await client.get(f"{conn.page_id}/picture", {"redirect": "0", "type": "large"})
            return (res.get("data") or {}).get("url")
        res = await client.get(conn.ig_user_id, {"fields": "profile_picture_url"})
        return res.get("profile_picture_url")


async def avatar(db: AsyncSession, kind: Kind) -> tuple[bytes, str]:
    conn = await get_connection(db)
    target = None if conn is None else (conn.page_id if kind == "page" else conn.ig_user_id)
    if conn is None or not target:
        raise AppError(404, "no_avatar", "Sem foto para mostrar.")
    key = (str(target), kind)
    hit = _cache.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1], hit[2]
    url = await _picture_url(conn, kind)
    if not url or not url.startswith("https://"):
        raise AppError(404, "no_avatar", "Sem foto para mostrar.")
    async with httpx.AsyncClient(
        transport=download_transport, timeout=10, follow_redirects=True
    ) as http:
        res = await http.get(url)
    ctype = res.headers.get("content-type", "").split(";")[0]
    if res.status_code != 200 or not ctype.startswith("image/") or len(res.content) > MAX_BYTES:
        raise AppError(404, "no_avatar", "Sem foto para mostrar.")
    if len(_cache) > 100:
        _cache.clear()
    _cache[key] = (time.monotonic() + TTL, res.content, ctype)
    return res.content, ctype
