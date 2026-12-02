"""Testes do servidor MCP pelo HTTP (JSON-RPC), como o Claude Desktop/Code chamaria."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import pytest
from httpx import AsyncClient

HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "MCP-Protocol-Version": "2025-06-18",
}


class MCP:
    def __init__(self, client: AsyncClient, key: str) -> None:
        self.client, self.key, self.n = client, key, 0

    async def rpc(self, method: str, params: dict[str, Any] | None = None) -> Any:
        self.n += 1
        res = await self.client.post(
            "/mcp",
            headers={**HEADERS, "Authorization": f"Bearer {self.key}"},
            json={"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert "error" not in body, body
        return body["result"]

    async def call(self, tool: str, **arguments: Any) -> tuple[bool, Any]:
        result = await self.rpc("tools/call", {"name": tool, "arguments": arguments})
        text = result["content"][0]["text"]
        try:
            return result.get("isError", False), json.loads(text)
        except ValueError:
            return result.get("isError", False), text


async def _key(client: AsyncClient, scopes: list[str]) -> str:
    res = await client.post("/api/v1/api-keys", json={"name": "Claude", "scopes": scopes})
    assert res.status_code == 201, res.text
    return str(res.json()["key"])


@pytest.fixture
async def running(logged_client: AsyncClient) -> AsyncIterator[AsyncClient]:
    # O httpx de teste não dispara o "lifespan": ligamos o gerenciador de sessões na mão,
    # numa tarefa própria (ele precisa entrar e sair na mesma tarefa).
    app = logged_client._transport.app  # type: ignore[attr-defined]
    started, stop = asyncio.Event(), asyncio.Event()

    async def runner() -> None:
        async with app.state.mcp_server.session_manager.run():
            started.set()
            await stop.wait()

    task = asyncio.create_task(runner())
    await started.wait()
    yield logged_client
    stop.set()
    await task


@pytest.fixture
async def mcp_rw(running: AsyncClient) -> MCP:
    m = MCP(running, await _key(running, ["read", "write"]))
    await m.rpc(
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "teste", "version": "1"},
        },
    )
    return m


async def test_requires_valid_api_key(running: AsyncClient) -> None:
    res = await running.post("/mcp", headers=HEADERS, json={"jsonrpc": "2.0", "id": 1})
    assert res.status_code == 401
    bad = await running.post(
        "/mcp", headers={**HEADERS, "Authorization": "Bearer crm_x_y"}, json={}
    )
    assert bad.status_code == 401 and bad.json()["code"] == "invalid_api_key"


async def test_lists_tools_resources_and_prompts(mcp_rw: MCP) -> None:
    tools = {t["name"]: t for t in (await mcp_rw.rpc("tools/list"))["tools"]}
    for name in (
        "search_contacts",
        "get_contact",
        "list_pipelines",
        "create_contact",
        "move_opportunity_stage",
        "pause_campaign",
    ):
        assert name in tools
    assert tools["search_contacts"]["annotations"]["readOnlyHint"] is True
    assert not any("delete" in n for n in tools)
    resources = await mcp_rw.rpc("resources/list")
    assert "crm://pipelines" in [r["uri"] for r in resources["resources"]]
    prompts = await mcp_rw.rpc("prompts/list")
    assert "revisar_pipeline" in [p["name"] for p in prompts["prompts"]]


async def test_contact_flow_with_audit(mcp_rw: MCP, running: AsyncClient) -> None:
    err, created = await mcp_rw.call(
        "create_contact", name="Clínica Bella", phone="(34) 99876-5432", city="Patos de Minas"
    )
    assert not err, created
    assert created["phones"] == ["+5534998765432"] and created["url"].endswith(created["id"])

    err, dup = await mcp_rw.call("create_contact", name="Outra", phone="34998765432")
    assert err and "já" in str(dup).lower()

    err, found = await mcp_rw.call("search_contacts", query="bella")
    assert [c["name"] for c in found["contacts"]] == ["Clínica Bella"]

    err, opp = await mcp_rw.call(
        "create_opportunity", title="Site Bella", contact_id=created["id"], value="2500.00"
    )
    assert not err and opp["stage"] == "Novo lead" and opp["value"] == "2500.00"

    err, moved = await mcp_rw.call(
        "move_opportunity_stage", opportunity_id=opp["id"], stage="reunião agendada"
    )
    assert not err and moved["stage"] == "Reunião agendada"
    err, wrong = await mcp_rw.call(
        "move_opportunity_stage", opportunity_id=opp["id"], stage="Inexistente"
    )
    assert err and "Etapas deste pipeline" in str(wrong)

    err, _ = await mcp_rw.call("add_note", text="Pediu proposta", contact_id=created["id"])
    assert not err
    err, task = await mcp_rw.call(
        "create_task", title="Enviar proposta", contact_id=created["id"], due_date="2026-12-10"
    )
    assert not err and task["due_date"] == "2026-12-10"

    err, detail = await mcp_rw.call("get_contact", contact_id=created["id"])
    assert detail["opportunities"][0]["title"] == "Site Bella"
    assert "Enviar proposta" in [t["title"] for t in detail["open_tasks"]]
    assert any(a["body"] == "Pediu proposta" for a in detail["timeline"])

    audit = (await running.get("/api/v1/audit", params={"action": "mcp."})).json()
    actions = {i["action"] for i in audit["items"]}
    assert {"mcp.create_contact", "mcp.create_opportunity", "mcp.move_opportunity_stage"} <= actions


async def test_read_only_key_cannot_write(running: AsyncClient) -> None:
    m = MCP(running, await _key(running, ["read"]))
    err, msg = await m.call("create_contact", name="X", phone="34999990000")
    assert err and "leitura" in str(msg)
    err, data = await m.call("list_pipelines")
    assert not err and data["pipelines"][0]["stages"]


async def test_pause_campaign_needs_confirmation(mcp_rw: MCP) -> None:
    err, msg = await mcp_rw.call("pause_campaign", campaign_id="123")
    assert err and "confirm=true" in str(msg)


async def test_resource_and_summary(mcp_rw: MCP) -> None:
    res = await mcp_rw.rpc("resources/read", {"uri": "crm://pipelines"})
    data = json.loads(res["contents"][0]["text"])
    assert data["pipelines"]
    err, summary = await mcp_rw.call("get_dashboard_summary")
    assert not err and "mrr" in summary
