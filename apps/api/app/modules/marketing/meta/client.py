"""Adaptador da Graph API da Meta (Marketing API, Páginas e Instagram).

Tudo o que fala com a Meta passa por aqui: versão fixa (`META_GRAPH_VERSION`), `appsecret_proof`
em toda chamada (recomendação da Meta para apps de servidor), paginação e tradução dos erros
da Meta para mensagens em pt-BR (`MetaError`, que é um `AppError`).

Referências (developers.facebook.com, v27.0):
- Erros e limites: códigos 190 (token), 4/17/32/613/80000-80014 (limite), 10/200-299 (permissão).
- Uso dos limites vem nos headers X-Business-Use-Case-Usage / X-App-Usage / X-Ad-Account-Usage.
"""

import hashlib
import hmac
import json
import logging
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger("app.meta")

RATE_LIMIT_CODES = {4, 17, 32, 613, *range(80000, 80015)}
USAGE_HEADERS = ("x-business-use-case-usage", "x-app-usage", "x-ad-account-usage")

# Último uso de limite informado pela Meta (mostrado na tela de conexão).
last_usage: dict[str, Any] = {}


def _strip_token(url: str) -> str:
    """Os links de paginação da Meta (`paging.next`) trazem o access_token na URL: tiramos."""
    if "access_token=" not in url:
        return url
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if k != "access_token"]
    return urlunsplit(parts._replace(query=urlencode(query)))


class MetaError(AppError):
    """Erro devolvido pela Meta, já traduzido. `meta` guarda o erro original (para o log)."""

    def __init__(self, status_code: int, code: str, message: str, meta: dict[str, Any]) -> None:
        super().__init__(status_code, code, message, details={"meta": meta})
        self.meta = meta


def translate_error(payload: dict[str, Any], http_status: int) -> MetaError:
    err = payload.get("error") or {}
    code = int(err.get("code") or 0)
    subcode = err.get("error_subcode")
    # error_user_msg é a mensagem pensada para o usuário final (já vem traduzida às vezes).
    user_msg = err.get("error_user_msg") or err.get("message") or "Erro desconhecido da Meta."
    meta = {
        "code": code,
        "subcode": subcode,
        "type": err.get("type"),
        "message": err.get("message"),
        "fbtrace_id": err.get("fbtrace_id"),
    }
    if code == 190 or http_status == 401:
        return MetaError(
            401,
            "meta_token_invalid",
            "O token da Meta é inválido ou expirou. Gere um novo no Business Manager e conecte "
            "de novo em Configurações > Integrações.",
            meta,
        )
    if code in RATE_LIMIT_CODES:
        return MetaError(
            429,
            "meta_rate_limited",
            "A Meta limitou as chamadas por alguns minutos. Tente de novo daqui a pouco. "
            f"({user_msg})",
            meta,
        )
    if code == 10 or 200 <= code <= 299:
        return MetaError(
            403,
            "meta_permission",
            f"Falta permissão na Meta para esta ação: {user_msg}",
            meta,
        )
    text = f"{user_msg} {err.get('message') or ''}".lower()
    if "forma de pagamento" in text or "payment method" in text or "funding source" in text:
        return MetaError(
            402,
            "billing_required",
            "A conta de anúncios está sem forma de pagamento válida. Cadastre em "
            "business.facebook.com > Cobranças e pagamentos e tente de novo.",
            meta,
        )
    if code == 100:
        return MetaError(422, "meta_invalid_param", f"A Meta recusou os dados: {user_msg}", meta)
    return MetaError(502, "meta_error", f"Erro da Meta: {user_msg}", meta)


class MetaClient:
    def __init__(
        self,
        token: str,
        *,
        app_secret: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 30,
    ) -> None:
        settings = get_settings()
        self.token = token
        self.app_secret = app_secret
        self.base = f"{settings.meta_graph_url.rstrip('/')}/{settings.meta_graph_version}"
        self._client = httpx.AsyncClient(timeout=timeout, transport=transport)

    async def __aenter__(self) -> "MetaClient":
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._client.aclose()

    def _auth(self, token: str | None = None) -> tuple[dict[str, str], dict[str, str]]:
        """(headers, params). O token vai no header Authorization, nunca na URL: assim ele
        não aparece em logs de acesso nem de bibliotecas. O appsecret_proof (que sozinho não
        dá acesso a nada) vai como parâmetro."""
        tok = token or self.token
        params: dict[str, str] = {}
        if self.app_secret:
            proof = hmac.new(self.app_secret.encode(), tok.encode(), hashlib.sha256).hexdigest()
            params["appsecret_proof"] = proof
        return {"Authorization": f"Bearer {tok}"}, params

    @staticmethod
    def _encode(params: dict[str, Any]) -> dict[str, str]:
        """A Graph API espera listas/objetos como JSON dentro do parâmetro."""
        out: dict[str, str] = {}
        for key, value in params.items():
            if value is None:
                continue
            if isinstance(value, (dict, list)):
                out[key] = json.dumps(value, separators=(",", ":"))
            elif isinstance(value, bool):
                out[key] = "true" if value else "false"
            else:
                out[key] = str(value)
        return out

    async def _request(
        self,
        method: str,
        path_or_url: str,
        params: dict[str, Any] | None = None,
        *,
        token: str | None = None,
    ) -> dict[str, Any]:
        url = path_or_url if path_or_url.startswith("http") else f"{self.base}/{path_or_url}"
        url = _strip_token(url)
        query = self._encode(params or {})
        headers, auth = self._auth(token)
        try:
            if method == "GET":
                res = await self._client.get(url, params={**query, **auth}, headers=headers)
            else:
                res = await self._client.request(
                    method, url, data={**query, **auth}, headers=headers
                )
        except httpx.HTTPError as exc:
            raise AppError(502, "meta_unreachable", "Não foi possível falar com a Meta.") from exc
        for header in USAGE_HEADERS:
            if header in res.headers:
                last_usage[header] = res.headers[header]
        try:
            payload = res.json()
        except ValueError:
            payload = {}
        if res.status_code >= 400 or (isinstance(payload, dict) and "error" in payload):
            error = translate_error(payload if isinstance(payload, dict) else {}, res.status_code)
            logger.warning(
                "erro da Meta",
                extra={
                    "path": url.split("?")[0],
                    "meta_code": error.meta["code"],
                    "meta_subcode": error.meta["subcode"],
                    "meta_message": error.meta["message"],
                    "fbtrace_id": error.meta["fbtrace_id"],
                },
            )
            raise error
        return payload if isinstance(payload, dict) else {"data": payload}

    async def get(
        self, path: str, params: dict[str, Any] | None = None, *, token: str | None = None
    ) -> dict[str, Any]:
        return await self._request("GET", path, params, token=token)

    async def post(
        self, path: str, data: dict[str, Any] | None = None, *, token: str | None = None
    ) -> dict[str, Any]:
        return await self._request("POST", path, data, token=token)

    async def delete(self, path: str, *, token: str | None = None) -> dict[str, Any]:
        return await self._request("DELETE", path, token=token)

    async def paginate(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        max_pages: int = 20,
        token: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        """Percorre `data` de todas as páginas (segue `paging.next`)."""
        page = await self.get(path, params, token=token)
        for _ in range(max_pages):
            for item in page.get("data") or []:
                yield item
            next_url = (page.get("paging") or {}).get("next")
            if not next_url:
                return
            # O `next` já traz os parâmetros (inclusive o token); pedimos sem repetir.
            page = await self._request("GET", next_url, {}, token=token)
