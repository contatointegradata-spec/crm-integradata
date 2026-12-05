from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.webhooks.models import WebhookDelivery

BASE = "/api/v1/conversations"


async def test_inbound_creates_contact_and_logs_message(logged_client: AsyncClient) -> None:
    res = await logged_client.post(
        f"{BASE}/inbound",
        json={"phone": "5534991234567", "text": "Oi, quero um site", "name": "Bia"},
    )
    assert res.status_code == 200, res.text
    lead = res.json()
    assert lead["is_new"] is True
    assert lead["name"] == "Bia"
    assert lead["phone"] == "+5534991234567"

    # Sem o 9 (como o WhatsApp às vezes manda) acha o mesmo contato.
    again = await logged_client.post(f"{BASE}/inbound", json={"phone": "553491234567", "text": "?"})
    assert again.json()["contact_id"] == lead["contact_id"]
    assert again.json()["is_new"] is False

    found = await logged_client.get(f"{BASE}/contact", params={"phone": "+55 34 99123-4567"})
    assert found.json()["contact_id"] == lead["contact_id"]
    missing = await logged_client.get(f"{BASE}/contact", params={"phone": "5511988887777"})
    assert missing.status_code == 404

    timeline = (await logged_client.get(f"/api/v1/contacts/{lead['contact_id']}/timeline")).json()
    items = timeline["items"] if isinstance(timeline, dict) else timeline
    assert sum(1 for a in items if a["kind"] == "whatsapp") == 2


async def test_qualify_moves_to_qualified(logged_client: AsyncClient, db: AsyncSession) -> None:
    await logged_client.post(
        "/api/v1/webhooks",
        json={
            "name": "n8n",
            "url": "https://n8n.exemplo.com/webhook/crm",
            "events": ["lead.qualified"],
        },
    )
    res = await logged_client.post(
        f"{BASE}/qualify",
        json={
            "phone": "34991230000",
            "name": "Carlos",
            "interest": "Automação",
            "notes": "Quer automatizar o atendimento",
        },
    )
    assert res.status_code == 200, res.text
    lead = res.json()
    assert lead["stage"] == "Qualificado"
    assert lead["interest"] == "Automação"
    assert lead["status"] == "prospect"

    events = [d.event for d in (await db.execute(select(WebhookDelivery))).scalars()]
    assert "lead.qualified" in events

    # Qualificar de novo não duplica a oportunidade.
    again = await logged_client.post(
        f"{BASE}/qualify", json={"phone": "34991230000", "name": "Carlos", "interest": "Site"}
    )
    assert again.json()["opportunity_id"] == lead["opportunity_id"]


async def test_outbound_and_inbound_move_new_lead_forward(logged_client: AsyncClient) -> None:
    sheet = await logged_client.post(
        "/api/v1/imports/leads-sheet",
        json={
            "rows": [{"row_id": "7", "phone": "34991110000", "name": "Dani", "status": "ABORDADO"}]
        },
    )
    assert sheet.json()["created"] == 1
    out = await logged_client.post(
        f"{BASE}/outbound", json={"phone": "34991110000", "text": "Olá!", "kind": "prospecting"}
    )
    assert out.json()["stage"] == "Novo lead"
    res = await logged_client.post(f"{BASE}/inbound", json={"phone": "34991110000", "text": "Oi"})
    assert res.json()["stage"] == "Primeiro contato"


async def test_leads_sheet_import_is_idempotent(logged_client: AsyncClient) -> None:
    rows = [
        {
            "row_id": "2",
            "phone": "(34) 99100-0001",
            "name": "Ana",
            "status": "QUALIFICADO",
            "interest": "Site",
            "notes": "Pediu orçamento",
        },
        {"row_id": "3", "phone": "34991000002", "name": "Beto", "status": "RESPONDEU"},
        {"row_id": "4", "phone": "123", "name": "Ruim", "status": "NOVO"},
    ]
    dry = await logged_client.post(
        "/api/v1/imports/leads-sheet", json={"rows": rows, "dry_run": True}
    )
    assert dry.json()["created"] == 2
    assert (
        await logged_client.get(f"{BASE}/contact", params={"phone": "34991000002"})
    ).status_code == 404

    res = (await logged_client.post("/api/v1/imports/leads-sheet", json={"rows": rows})).json()
    assert res["created"] == 2 and res["skipped"] == 0
    assert res["errors"][0]["row_id"] == "4"
    assert res["by_stage"] == {"Qualificado": 1, "Primeiro contato": 1}

    again = (await logged_client.post("/api/v1/imports/leads-sheet", json={"rows": rows})).json()
    assert again["created"] == 0 and again["skipped"] == 2

    ana = (await logged_client.get(f"{BASE}/contact", params={"phone": "34991000001"})).json()
    assert ana["stage"] == "Qualificado" and ana["interest"] == "Site"
