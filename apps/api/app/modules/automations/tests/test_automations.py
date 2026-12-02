from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.automations import service
from app.modules.automations.models import AutomationRun


async def _contact(client: AsyncClient, **extra: Any) -> dict[str, Any]:
    res = await client.post(
        "/api/v1/contacts",
        json={"name": "Ana", "phones": [{"phone": "34999990000", "is_whatsapp": True}], **extra},
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _pipeline(client: AsyncClient) -> dict[str, Any]:
    return (await client.get("/api/v1/pipelines")).json()[0]


def test_conditions() -> None:
    data = {"stage": {"name": "Reunião agendada"}, "contact": {"tags": ["VIP", "Site"]}}
    assert service.check({"field": "stage.name", "op": "equals", "value": "reunião agendada"}, data)
    assert service.check({"field": "contact.tags", "op": "contains", "value": "vip"}, data)
    assert service.check({"field": "contact.tags", "op": "not_contains", "value": "x"}, data)
    assert service.check({"field": "source", "op": "is_empty"}, data)
    assert not service.check({"field": "stage.name", "op": "contains", "value": "ganho"}, data)
    assert service.render("Ligar para {{contact.name}}", {"contact": {"name": "Ana"}}) == (
        "Ligar para Ana"
    )


async def test_stage_change_creates_task_and_tag(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    pipeline = await _pipeline(logged_client)
    meeting = next(s for s in pipeline["stages"] if s["name"] == "Reunião agendada")
    res = await logged_client.post(
        "/api/v1/automations",
        json={
            "name": "Preparar reunião",
            "trigger": "opportunity.stage_changed",
            "conditions": [{"field": "stage.name", "op": "equals", "value": "Reunião agendada"}],
            "actions": [
                {"type": "create_task", "params": {"title": "Preparar proposta: {{title}}"}},
                {"type": "add_tag", "params": {"tag": "Reunião"}},
            ],
        },
    )
    assert res.status_code == 201, res.text
    contact = await _contact(logged_client)
    opp = (
        await logged_client.post(
            "/api/v1/opportunities", json={"title": "Site Ana", "contact_id": contact["id"]}
        )
    ).json()
    await logged_client.post(
        f"/api/v1/opportunities/{opp['id']}/move", json={"stage_id": meeting["id"]}
    )

    counts = await service.run_pending(db)
    await db.commit()
    assert counts["success"] == 1

    tasks = (await logged_client.get("/api/v1/tasks")).json()
    assert "Preparar proposta: Site Ana" in [t["title"] for t in tasks]
    detail = (await logged_client.get(f"/api/v1/contacts/{contact['id']}")).json()
    assert "Reunião" in [t["name"] for t in detail["tags"]]
    runs = (await logged_client.get("/api/v1/automations/runs")).json()
    assert runs[0]["status"] == "success"
    automation = (await logged_client.get("/api/v1/automations")).json()[0]
    assert automation["runs_count"] == 1 and automation["last_status"] == "success"


async def test_conditions_not_met_are_skipped(logged_client: AsyncClient, db: AsyncSession) -> None:
    await logged_client.post(
        "/api/v1/automations",
        json={
            "name": "Só de SP",
            "trigger": "contact.created",
            "conditions": [{"field": "state", "op": "equals", "value": "SP"}],
            "actions": [{"type": "add_tag", "params": {"tag": "SP"}}],
        },
    )
    await _contact(logged_client, state="MG")
    assert (await service.run_pending(db))["skipped"] == 1


async def test_webhook_action_and_errors(
    logged_client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.webhooks import service as wh

    async def _resolve(host: str, port: int) -> list[str]:
        return ["93.184.216.34"]

    monkeypatch.setattr(wh, "_resolve", _resolve)
    res = await logged_client.post(
        "/api/v1/automations",
        json={
            "name": "Avisar n8n",
            "trigger": "contact.created",
            "actions": [{"type": "call_webhook", "params": {"url": "https://n8n.exemplo.com/x"}}],
        },
    )
    assert res.status_code == 201, res.text
    await _contact(logged_client)
    run = (await service.list_runs(db, None))[0]
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        return httpx.Response(500)

    await service.execute(db, run, transport=httpx.MockTransport(handler))
    assert seen["url"] == "https://n8n.exemplo.com/x"
    assert run.status == "error" and "500" in (run.detail or "")


async def test_invalid_actions_are_rejected(logged_client: AsyncClient) -> None:
    bad = await logged_client.post(
        "/api/v1/automations",
        json={
            "name": "x",
            "trigger": "contact.created",
            "actions": [{"type": "move_stage", "params": {}}],
        },
    )
    assert bad.status_code == 422
    local = await logged_client.post(
        "/api/v1/automations",
        json={
            "name": "x",
            "trigger": "contact.created",
            "actions": [{"type": "call_webhook", "params": {"url": "http://localhost/x"}}],
        },
    )
    assert local.status_code == 422


async def test_scheduled_trigger_runs_once_per_day(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    await logged_client.post(
        "/api/v1/automations",
        json={
            "name": "Atrasadas",
            "trigger": "task.overdue",
            "actions": [{"type": "create_task", "params": {"title": "Cobrar: {{title}}"}}],
        },
    )
    await logged_client.post("/api/v1/tasks", json={"title": "Ligar", "due_date": "2020-01-01"})
    first = await service.scan_scheduled(db)
    second = await service.scan_scheduled(db)
    await db.commit()
    assert first["task.overdue"] == 1 and second["task.overdue"] == 0
    assert (await service.run_pending(db))["success"] == 1
    assert len(await service.list_runs(db, None)) == 1
    assert isinstance((await service.list_runs(db, None))[0], AutomationRun)
