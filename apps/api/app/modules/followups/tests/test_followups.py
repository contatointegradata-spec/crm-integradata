import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.followups import service
from app.modules.followups.models import Cadence, FollowupRun
from app.modules.webhooks.models import WebhookDelivery

# 2026-12-02 é uma quarta-feira. Brasília = UTC-3.
WED_10H = datetime(2026, 12, 2, 13, 0, tzinfo=UTC)
WED_19H = datetime(2026, 12, 2, 22, 0, tzinfo=UTC)
FRI_19H = datetime(2026, 12, 4, 22, 0, tzinfo=UTC)


def _cadence() -> Cadence:
    return Cadence(
        name="c",
        trigger="lead.qualified",
        steps=[{"delay_hours": 1, "objective": "x"}],
        business_hours=True,
        start_hour=8,
        end_hour=18,
        weekdays=[0, 1, 2, 3, 4],
        is_active=True,
    )


def test_next_business_time() -> None:
    c = _cadence()
    assert service.next_business_time(WED_10H, c) == WED_10H
    # Depois das 18h: dia seguinte às 08:00 (11:00 UTC).
    assert service.next_business_time(WED_19H, c) == datetime(2026, 12, 3, 11, 0, tzinfo=UTC)
    # Sexta à noite: segunda às 08:00.
    assert service.next_business_time(FRI_19H, c) == datetime(2026, 12, 7, 11, 0, tzinfo=UTC)
    c.business_hours = False
    assert service.next_business_time(WED_19H, c) == WED_19H


async def _qualified(client: AsyncClient, phone: str) -> dict:
    res = await client.post(
        "/api/v1/conversations/qualify",
        json={"phone": phone, "name": "Lead", "interest": "Site"},
    )
    assert res.status_code == 200, res.text
    return res.json()


async def test_dispatch_sent_and_completion(
    logged_client: AsyncClient, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await logged_client.post(
        "/api/v1/webhooks",
        json={
            "name": "n8n",
            "url": "https://n8n.exemplo.com/webhook/f",
            "events": ["followup.due"],
        },
    )
    await _qualified(logged_client, "34991000010")
    await _qualified(logged_client, "34991000011")
    monkeypatch.setattr(service, "daily_limit", lambda: 1)

    # Ainda não venceu (primeiro passo é em 2 h).
    assert (await service.dispatch_due(db, now=datetime.now(UTC)))["dispatched"] == 0
    later = service.next_business_time(datetime.now(UTC) + timedelta(days=1), _cadence())
    counts = await service.dispatch_due(db, now=later)
    await db.commit()
    assert counts["dispatched"] == 1 and counts["deferred"] == 1  # limite diário = 1

    delivery = (
        await db.execute(select(WebhookDelivery).where(WebhookDelivery.event == "followup.due"))
    ).scalar_one()
    payload = delivery.payload["data"]
    assert payload["step"] == 1 and payload["total_steps"] == 3
    assert payload["contact"]["whatsapp"].startswith("+55")
    assert payload["interest"] == "Site"
    run_id = payload["followup_id"]

    res = await logged_client.post(
        f"/api/v1/followups/{run_id}/sent", json={"text": "Oi! Tudo bem?"}
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "active"
    msgs = (await logged_client.get(f"/api/v1/followups/{run_id}/messages")).json()
    assert msgs[0]["text"] == "Oi! Tudo bem?"
    # Os outros dois passos; depois do último a cadência termina.
    for _ in range(2):
        await logged_client.post(f"/api/v1/followups/{run_id}/sent", json={"text": "..."})
    db.expire_all()
    run = await db.get(FollowupRun, uuid.UUID(run_id))
    assert run is not None and run.status == "done"
    again = await logged_client.post(f"/api/v1/followups/{run_id}/sent", json={"text": "x"})
    assert again.status_code == 409


async def test_meeting_stage_and_opt_out_stop(logged_client: AsyncClient, db: AsyncSession) -> None:
    lead = await _qualified(logged_client, "34991000020")
    pipelines = (await logged_client.get("/api/v1/pipelines")).json()
    stages = next(p for p in pipelines if p["name"] == "Prospecção (outbound)")["stages"]
    meeting = next(s for s in stages if s["name"] == "Reunião agendada")
    res = await logged_client.post(
        f"/api/v1/opportunities/{lead['opportunity_id']}/move", json={"stage_id": meeting["id"]}
    )
    assert res.status_code == 200, res.text
    run = (await db.execute(select(FollowupRun))).scalar_one()
    assert run.status == "stopped" and (run.stop_reason or "").startswith("etapa")

    # Opt-out: nem começa.
    await logged_client.patch(
        f"/api/v1/contacts/{lead['contact_id']}", json={"consent_status": "opt_out"}
    )
    cadence = (await logged_client.get("/api/v1/followups/cadences")).json()[0]
    res = await logged_client.post(
        "/api/v1/followups/runs",
        json={"cadence_id": cadence["id"], "contact_id": lead["contact_id"]},
    )
    assert res.status_code == 409


async def test_cadence_api_and_queue(logged_client: AsyncClient) -> None:
    cadences = (await logged_client.get("/api/v1/followups/cadences")).json()
    assert cadences[0]["name"] == "Lead qualificado (padrão)"
    bad = await logged_client.post(
        "/api/v1/followups/cadences",
        json={
            "name": "Perdidos",
            "trigger": "remarketing_lost",
            "steps": [{"delay_hours": 0, "objective": "Reabrir conversa"}],
        },
    )
    assert bad.status_code == 422  # faltou "depois de quantos dias"
    res = await logged_client.post(
        "/api/v1/followups/cadences",
        json={
            "name": "Perdidos",
            "trigger": "remarketing_lost",
            "remarketing_days": 60,
            "steps": [{"delay_hours": 0, "objective": "Reabrir conversa com novidade"}],
        },
    )
    assert res.status_code == 201, res.text
    cid = res.json()["id"]
    body = {**res.json(), "is_active": False}
    upd = await logged_client.put(f"/api/v1/followups/cadences/{cid}", json=body)
    assert upd.json()["is_active"] is False

    lead = await _qualified(logged_client, "34991000030")
    queue = (await logged_client.get("/api/v1/followups/runs", params={"status": "pending"})).json()
    assert queue[0]["contact_id"] == lead["contact_id"] and queue[0]["step"] == 1
    stop = await logged_client.post(f"/api/v1/followups/{queue[0]['id']}/stop")
    assert stop.json()["status"] == "stopped"
    stats = (await logged_client.get("/api/v1/followups/stats")).json()
    assert stats["active"] == 0
    assert (await logged_client.delete(f"/api/v1/followups/cadences/{cid}")).status_code == 204
