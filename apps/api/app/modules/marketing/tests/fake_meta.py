"""Uma "Meta de mentira" para os testes: responde a Graph API por caminho, sem rede."""

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs

import httpx

Handler = Callable[[httpx.Request, dict[str, str]], Any]


class FakeMeta:
    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], Any] = {}
        self.calls: list[tuple[str, str, dict[str, str]]] = []

    def on(self, method: str, path: str, response: Any) -> None:
        """`response`: dict (JSON), (status, dict) ou função(request, params)."""
        self.routes[(method, path)] = response

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.split("/", 2)[2]  # tira "/v27.0/"
        if request.method == "GET":
            params = dict(request.url.params.items())
        else:
            params = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        # A Meta aceita o token no header; garantimos que ele nunca vai na URL.
        assert "access_token" not in request.url.params
        self.calls.append((request.method, path, params))
        response = self.routes.get((request.method, path))
        if response is None:
            return httpx.Response(
                400, json={"error": {"message": f"rota não simulada: {path}", "code": 100}}
            )
        if callable(response):
            response = response(request, params)
        status, body = response if isinstance(response, tuple) else (200, response)
        return httpx.Response(status, content=json.dumps(body), headers={"x-app-usage": "{}"})

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


def standard_meta() -> FakeMeta:
    meta = FakeMeta()
    meta.on("GET", "me", {"id": "100", "name": "CRM Integradata (System User)"})
    meta.on(
        "GET",
        "me/permissions",
        {
            "data": [
                {"permission": "ads_read", "status": "granted"},
                {"permission": "ads_management", "status": "granted"},
                {"permission": "leads_retrieval", "status": "declined"},
            ]
        },
    )
    meta.on(
        "GET",
        "me/adaccounts",
        {"data": [{"id": "act_111", "name": "Integradata Ads", "currency": "BRL"}]},
    )
    meta.on(
        "GET",
        "me/accounts",
        {
            "data": [
                {
                    "id": "222",
                    "name": "Integradata",
                    "instagram_business_account": {"id": "333", "username": "integradata"},
                }
            ]
        },
    )
    meta.on(
        "GET",
        "act_111",
        {
            "id": "act_111",
            "name": "Integradata Ads",
            "currency": "BRL",
            "timezone_name": "America/Sao_Paulo",
        },
    )
    meta.on(
        "GET",
        "222",
        {
            "id": "222",
            "name": "Integradata",
            "access_token": "PAGE-TOKEN",
            "instagram_business_account": {"id": "333", "username": "integradata"},
        },
    )
    meta.on("POST", "222/subscribed_apps", {"success": True})
    return meta
