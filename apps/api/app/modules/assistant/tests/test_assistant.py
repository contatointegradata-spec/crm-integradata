"""Assistente de IA: leitura roda direto, escrita só depois da aprovação."""

import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.assistant import service
from app.modules.contacts.models import Contact


def _msg(content: list[dict[str, Any]], stop: str) -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": content,
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {"input_tokens": 100, "output_tokens": 50},
    }


def _tool_use(tool_id: str, name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {"type": "tool_use", "id": tool_id, "name": name, "input": args}


class FakeClaude:
    """Responde em sequência; guarda os corpos recebidos."""

    def __init__(self, replies: list[dict[str, Any]]) -> None:
        self.replies = replies
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.bodies.append(json.loads(request.content))
        return httpx2.Response(200, json=self.replies.pop(0))


@pytest.fixture
def claude(monkeypatch: pytest.MonkeyPatch) -> Callable[[list[dict[str, Any]]], FakeClaude]:
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "sk-test")

    def install(replies: list[dict[str, Any]]) -> FakeClaude:
        fake = FakeClaude(replies)
        monkeypatch.setattr(
            service,
            "_http_client",
            lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(fake)),
        )
        return fake

    return install


async def test_status_lists_tools(logged_client: AsyncClient) -> None:
    res = await logged_client.get("/api/v1/assistant/status")
    assert res.status_code == 200
    tools = {t["name"]: t for t in res.json()["tools"]}
    assert tools["search_contacts"]["read_only"] is True
    assert tools["create_contact"]["read_only"] is False


async def test_not_configured(logged_client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    res = await logged_client.post(
        "/api/v1/assistant/chat", json={"messages": [{"role": "user", "content": "oi"}]}
    )
    assert res.status_code == 409 and res.json()["code"] == "ai_not_configured"


async def test_read_tool_runs_without_approval(
    logged_client: AsyncClient, claude: Callable[[list[dict[str, Any]]], FakeClaude]
) -> None:
    fake = claude(
        [
            _msg([_tool_use("tu1", "search_contacts", {"query": "Maria"})], "tool_use"),
            _msg([{"type": "text", "text": "Não achei ninguém chamado Maria."}], "end_turn"),
        ]
    )
    res = await logged_client.post(
        "/api/v1/assistant/chat",
        json={"messages": [{"role": "user", "content": "Ache a Maria"}]},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["reply"] == "Não achei ninguém chamado Maria."
    assert body["pending"] == []
    assert body["tools_used"] == [
        {"tool": "search_contacts", "label": "Buscar contatos", "ok": True}
    ]
    # O resultado da tool voltou ao modelo na 2ª chamada.
    second = fake.bodies[1]["messages"]
    assert second[-1]["content"][0]["tool_use_id"] == "tu1"
    assert "is_error" not in second[-1]["content"][0]
    assert {t["name"] for t in fake.bodies[0]["tools"]} >= {"search_contacts", "create_contact"}


async def test_write_tool_waits_for_approval(
    logged_client: AsyncClient,
    db: AsyncSession,
    claude: Callable[[list[dict[str, Any]]], FakeClaude],
) -> None:
    create = _tool_use("tu2", "create_contact", {"name": "João Teste", "phone": "+5534999990000"})
    claude([_msg([{"type": "text", "text": "Vou criar."}, create], "tool_use")])
    first = await logged_client.post(
        "/api/v1/assistant/chat",
        json={"messages": [{"role": "user", "content": "Cadastre o João"}]},
    )
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["pending"][0]["id"] == "tu2" and body["pending"][0]["label"] == "Criar contato"
    assert await db.scalar(select(Contact).where(Contact.name == "João Teste")) is None

    # Recusou: nada é criado e o modelo fica sabendo.
    fake = claude([_msg([{"type": "text", "text": "Ok, não criei."}], "end_turn")])
    denied = await logged_client.post(
        "/api/v1/assistant/chat", json={"messages": body["messages"], "approve": []}
    )
    assert denied.status_code == 200, denied.text
    result = fake.bodies[0]["messages"][-1]["content"][0]
    assert result["is_error"] is True and "não autorizou" in result["content"]
    assert await db.scalar(select(Contact).where(Contact.name == "João Teste")) is None

    # Aprovou: cria de verdade.
    claude([_msg([{"type": "text", "text": "Pronto, criei o João."}], "end_turn")])
    approved = await logged_client.post(
        "/api/v1/assistant/chat", json={"messages": body["messages"], "approve": ["tu2"]}
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["tools_used"][0] == {
        "tool": "create_contact",
        "label": "Criar contato",
        "ok": True,
    }
    db.expire_all()
    assert await db.scalar(select(Contact).where(Contact.name == "João Teste")) is not None
