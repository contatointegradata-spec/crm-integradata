"""Chamadas HTTP ao Google (OAuth2 e Calendar API v3).

Os testes trocam `transport` por um `httpx.MockTransport` (nenhuma chamada real).
"""

import time
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105 (URL, não senha)
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
CALENDAR_URL = "https://www.googleapis.com/calendar/v3"
SCOPES = (
    "openid",
    "email",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
)

transport: httpx.AsyncBaseTransport | None = None  # trocado nos testes
_access: dict[str, tuple[str, float]] = {}  # refresh token -> (access token, expira em)


class GoogleError(AppError):
    pass


def redirect_uri() -> str:
    return get_settings().public_url.rstrip("/") + "/api/v1/google/oauth/callback"


def configured() -> bool:
    s = get_settings()
    return bool(s.google_oauth_client_id and s.google_oauth_client_secret)


def authorize_url(state: str) -> str:
    params = {
        "client_id": get_settings().google_oauth_client_id,
        "redirect_uri": redirect_uri(),
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",  # para receber o refresh token
        "prompt": "consent",  # garante o refresh token mesmo em reconexões
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=20, transport=transport)


def _raise(res: httpx.Response) -> None:
    if res.status_code < 400:
        return
    try:
        body = res.json()
    except ValueError:
        body = {}
    err = body.get("error")
    detail = err.get("message") if isinstance(err, dict) else body.get("error_description") or err
    if res.status_code in (400, 401) and (err == "invalid_grant" or res.status_code == 401):
        raise GoogleError(
            502,
            "google_auth",
            "A conexão com o Google expirou ou foi revogada. Conecte a conta de novo.",
        )
    raise GoogleError(
        502, "google_error", f"O Google recusou a operação: {detail or res.status_code}"
    )


async def exchange_code(code: str) -> dict[str, Any]:
    s = get_settings()
    async with _client() as c:
        res = await c.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": s.google_oauth_client_id,
                "client_secret": s.google_oauth_client_secret,
                "redirect_uri": redirect_uri(),
                "grant_type": "authorization_code",
            },
        )
    _raise(res)
    return dict(res.json())


async def userinfo(access_token: str) -> dict[str, Any]:
    async with _client() as c:
        res = await c.get(USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"})
    _raise(res)
    return dict(res.json())


async def access_token(refresh_token: str) -> str:
    cached = _access.get(refresh_token)
    if cached and cached[1] > time.time() + 60:
        return cached[0]
    s = get_settings()
    async with _client() as c:
        res = await c.post(
            TOKEN_URL,
            data={
                "client_id": s.google_oauth_client_id,
                "client_secret": s.google_oauth_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
    _raise(res)
    body = res.json()
    token = str(body["access_token"])
    _access[refresh_token] = (token, time.time() + float(body.get("expires_in", 3600)))
    return token


async def revoke(refresh_token: str) -> None:
    _access.pop(refresh_token, None)
    async with _client() as c:
        await c.post(REVOKE_URL, data={"token": refresh_token})  # melhor esforço


async def calendar(
    refresh_token: str,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
    json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    token = await access_token(refresh_token)
    async with _client() as c:
        res = await c.request(
            method,
            f"{CALENDAR_URL}{path}",
            params=params,
            json=json,
            headers={"Authorization": f"Bearer {token}"},
        )
    _raise(res)
    return dict(res.json()) if res.content else {}
