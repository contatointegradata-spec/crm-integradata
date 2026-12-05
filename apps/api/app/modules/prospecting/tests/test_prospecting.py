"""Prospecção por nicho: tag na empresa → fila → liberação ritmada → confirmação do n8n."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.automations.models import Automation
from app.modules.automations.service import run_pending
from app.modules.opportunities.models import Opportunity
from app.modules.pipelines.models import Stage
from app.modules.prospecting import service
from app.modules.prospecting.models import ProspectItem
from app.modules.webhooks.models import WebhookDelivery

BASE = "/api/v1/prospecting"
# Terça-feira, 10:00 em Brasília (13:00 UTC): dentro da janela padrão.
TUESDAY_10H = datetime(2026, 12, 8, 13, 0, tzinfo=UTC)
SATURDAY_10H = datetime(2026, 12, 12, 13, 0, tzinfo=UTC)
OWNER_PHONE = "+5534988887777"

SETTINGS: dict[str, Any] = {
    "test_mode": False,
    "test_phone": None,
    "paused": False,
    "daily_limit": 30,
    "start_hour": 9,
    "end_hour": 17,
    "weekdays_only": True,
    "min_gap_minutes": 5,
    "max_gap_minutes": 10,
}


async def _setup(client: AsyncClient, **settings: Any) -> dict[str, Any]:
    """Tag + nicho + destino do webhook + configurações. Devolve o nicho."""
    tag = (await client.post("/api/v1/tags", json={"name": "Barbearia"})).json()
    res = await client.post(
        f"{BASE}/niches",
        json={
            "tag_id": tag["id"],
            "name": "Barbearias",
            "pains": "Agenda bagunçada no WhatsApp",
            "offer": "Agendamento automático",
            "tone": "descontraído",
        },
    )
    assert res.status_code == 201, res.text
    hook = await client.post(
        "/api/v1/webhooks",
        json={
            "name": "n8n 09",
            "url": "https://n8n.exemplo.com/webhook/p",
            "events": ["prospect.due"],
        },
    )
    assert hook.status_code == 201, hook.text
    saved = await client.put(f"{BASE}/settings", json={**SETTINGS, **settings})
    assert saved.status_code == 200, saved.text
    return {**res.json(), "tag": tag}


async def _company(client: AsyncClient, name: str, phone: str | None, **extra: Any) -> str:
    body: dict[str, Any] = {"name": name, "city": "Patos de Minas", **extra}
    if phone:
        body["phone"] = phone
    res = await client.post("/api/v1/companies", json=body)
    assert res.status_code == 201, res.text
    return str(res.json()["id"])


async def _items(db: AsyncSession) -> list[ProspectItem]:
    db.expire_all()
    return list(
        (await db.execute(select(ProspectItem).order_by(ProspectItem.created_at))).scalars()
    )


async def test_niche_creates_automation_and_bulk_tag_enqueues(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    niche = await _setup(logged_client)
    automation = await db.get(Automation, uuid.UUID(niche["automation_id"]))
    assert automation is not None
    assert automation.trigger == "company.tagged"
    assert automation.actions[0]["type"] == "prospect_whatsapp"

    with_phone = await _company(logged_client, "Barbearia do Zé", "34991110001")
    no_phone = await _company(logged_client, "Barbearia Sem Fone", None)
    res = await logged_client.post(
        "/api/v1/companies/bulk",
        json={"ids": [with_phone, no_phone], "action": "add_tags", "tag_ids": [niche["tag"]["id"]]},
    )
    assert res.status_code == 200, res.text
    await run_pending(db)
    await db.commit()

    items = {str(i.company_id): i for i in await _items(db)}
    assert len(items) == 2
    assert items[with_phone].status == "queued"
    assert items[no_phone].status == "skipped"
    assert items[no_phone].reason == "empresa sem telefone"

    # Tirar e pôr a tag de novo não duplica quem ainda está na fila.
    for action in ("remove_tags", "add_tags"):
        await logged_client.post(
            "/api/v1/companies/bulk",
            json={"ids": [with_phone], "action": action, "tag_ids": [niche["tag"]["id"]]},
        )
    await run_pending(db)
    await db.commit()
    assert len(await _items(db)) == 2

    listed = (await logged_client.get(f"{BASE}/niches")).json()
    assert listed[0]["counts"] == {"queued": 1, "skipped": 1}
    queue = (await logged_client.get(f"{BASE}/items", params={"status": "queued"})).json()
    assert [i["company_name"] for i in queue["items"]] == ["Barbearia do Zé"]


async def test_create_and_update_company_emit_tagged(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    niche = await _setup(logged_client)
    tag_id = niche["tag"]["id"]
    await _company(logged_client, "Nasce com tag", "34991110002", tag_ids=[tag_id])
    later = await _company(logged_client, "Recebe depois", "34991110003")
    res = await logged_client.patch(f"/api/v1/companies/{later}", json={"tag_ids": [tag_id]})
    assert res.status_code == 200, res.text
    await run_pending(db)
    await db.commit()
    assert [i.status for i in await _items(db)] == ["queued", "queued"]


async def test_dispatch_window_gap_and_limit(logged_client: AsyncClient, db: AsyncSession) -> None:
    niche = await _setup(logged_client, daily_limit=2)
    for n in range(3):
        await _company(
            logged_client, f"Barbearia {n}", f"3499111000{n + 4}", tag_ids=[niche["tag"]["id"]]
        )
    await run_pending(db)
    await db.commit()

    assert (await service.dispatch_due(db, SATURDAY_10H))["status"] == "outside_window"
    first = await service.dispatch_due(db, TUESDAY_10H)
    assert first["status"] == "dispatched"
    await db.commit()
    # Logo depois: espera o intervalo sorteado (5 a 10 min).
    assert (await service.dispatch_due(db, TUESDAY_10H + timedelta(minutes=1)))[
        "status"
    ] == "waiting"
    second = await service.dispatch_due(db, TUESDAY_10H + timedelta(minutes=11))
    assert second["status"] == "dispatched"
    await db.commit()
    # Limite diário (2) atingido.
    assert (await service.dispatch_due(db, TUESDAY_10H + timedelta(minutes=30)))[
        "status"
    ] == "daily_limit"

    deliveries = list((await db.execute(select(WebhookDelivery))).scalars())
    assert [d.event for d in deliveries] == ["prospect.due", "prospect.due"]
    data = deliveries[0].payload["data"]
    assert data["test_mode"] is False
    assert data["send_to"] == data["company"]["phone"]
    assert data["niche"]["pains"] == "Agenda bagunçada no WhatsApp"
    assert data["callbacks"]["sent"].endswith(f"/api/v1/prospecting/items/{data['item_id']}/sent")


async def test_paused_and_no_endpoint_do_not_dispatch(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    niche = await _setup(logged_client, paused=True)
    await _company(logged_client, "Barbearia X", "34991110010", tag_ids=[niche["tag"]["id"]])
    await run_pending(db)
    await db.commit()
    assert (await service.dispatch_due(db, TUESDAY_10H))["status"] == "paused"
    await logged_client.put(f"{BASE}/settings", json=SETTINGS)
    hooks = (await logged_client.get("/api/v1/webhooks")).json()
    await logged_client.patch(f"/api/v1/webhooks/{hooks[0]['id']}", json={"is_active": False})
    db.expire_all()
    assert (await service.dispatch_due(db, TUESDAY_10H))["status"] == "no_endpoint"
    settings = (await logged_client.get(f"{BASE}/settings")).json()
    assert settings["has_endpoint"] is False
    assert settings["queued"] == 1


async def test_sent_creates_contact_opportunity_and_niche_summary(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    niche = await _setup(logged_client)
    company_id = await _company(
        logged_client, "Barbearia Navalha", "34991110020", tag_ids=[niche["tag"]["id"]]
    )
    await run_pending(db)
    await service.dispatch_due(db, TUESDAY_10H)
    await db.commit()
    item_id = (await _items(db))[0].id

    res = await logged_client.post(
        f"{BASE}/items/{item_id}/sent",
        json={"text": "Oi! Vi a Navalha no Google...", "phone": "5534991110020"},
    )
    assert res.status_code == 200, res.text
    out = res.json()
    assert out["status"] == "sent"
    assert out["contact_id"]

    contact = (await logged_client.get(f"/api/v1/contacts/{out['contact_id']}")).json()
    assert contact["company"]["id"] == company_id
    db.expire_all()
    opp = await db.scalar(
        select(Opportunity).where(Opportunity.contact_id == uuid.UUID(contact["id"]))
    )
    assert opp is not None
    stage = await db.get(Stage, opp.stage_id)
    assert stage is not None and stage.name == "Novo lead"

    # Confirmação repetida (retentativa do n8n) não duplica nada.
    again = await logged_client.post(f"{BASE}/items/{item_id}/sent", json={"text": "x"})
    assert again.json()["message"] == "Oi! Vi a Navalha no Google..."
    opps = await db.execute(
        select(Opportunity).where(Opportunity.contact_id == uuid.UUID(contact["id"]))
    )
    assert len(list(opps.scalars())) == 1

    # A resposta do lead chega ao agente com o roteiro do nicho.
    lead = (
        await logged_client.post(
            "/api/v1/conversations/inbound", json={"phone": "5534991110020", "text": "Opa, como?"}
        )
    ).json()
    assert lead["is_new"] is False
    assert lead["stage"] == "Primeiro contato"
    assert lead["niche"]["name"] == "Barbearias"
    assert lead["niche"]["offer"] == "Agendamento automático"
    assert lead["niche"]["test_mode"] is False


async def test_test_mode_sends_to_owner_and_keeps_funnel_clean(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    niche = await _setup(logged_client, test_mode=True, test_phone=OWNER_PHONE)
    await _company(logged_client, "Barbearia Teste", "34991110030", tag_ids=[niche["tag"]["id"]])
    await run_pending(db)
    await db.commit()
    # Modo teste ignora a janela de horário (sábado).
    assert (await service.dispatch_due(db, SATURDAY_10H))["status"] == "dispatched"
    await db.commit()
    item = (await _items(db))[0]
    assert item.test_mode is True
    assert item.phone == OWNER_PHONE
    company_id, niche_id = item.company_id, item.niche_id

    res = await logged_client.post(f"{BASE}/items/{item.id}/sent", json={"text": "Mensagem teste"})
    assert res.json()["status"] == "test"
    assert res.json()["contact_id"] is None
    db.expire_all()
    assert await db.scalar(select(Opportunity.id)) is None

    # O dono responde do próprio número: o agente recebe o nicho e a empresa do teste.
    lead = (
        await logged_client.post(
            "/api/v1/conversations/inbound", json={"phone": OWNER_PHONE, "text": "Quanto custa?"}
        )
    ).json()
    assert lead["niche"]["name"] == "Barbearias"
    assert lead["niche"]["company"] == "Barbearia Teste"
    assert lead["niche"]["test_mode"] is True

    # Teste concluído: a empresa pode entrar na fila de novo (para o envio real).
    code, _ = await service.enqueue_company(db, company_id, niche_id)
    assert code == "queued"


async def test_skipped_failed_cancel_and_stale(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    niche = await _setup(logged_client)
    for n in range(3):
        await _company(
            logged_client, f"Barbearia {n}", f"3499111004{n}", tag_ids=[niche["tag"]["id"]]
        )
    await run_pending(db)
    await db.commit()
    first, second, third = [i.id for i in await _items(db)]
    # Cancelar na tela tira da fila antes de sair.
    assert (await logged_client.post(f"{BASE}/items/{third}/cancel")).status_code == 204

    await service.dispatch_due(db, TUESDAY_10H)
    await db.commit()
    res = await logged_client.post(f"{BASE}/items/{first}/skipped", json={"reason": "sem WhatsApp"})
    assert res.json()["status"] == "skipped"
    # Já finalizado: não dá para cancelar nem mudar de novo.
    assert (await logged_client.post(f"{BASE}/items/{first}/cancel")).status_code == 409
    again = await logged_client.post(f"{BASE}/items/{first}/failed", json={"reason": "x"})
    assert again.json()["status"] == "skipped"

    # Pulado (sem WhatsApp) não conta no intervalo: o próximo sai em seguida.
    db.expire_all()
    result = await service.dispatch_due(db, TUESDAY_10H + timedelta(minutes=1))
    assert result == {"status": "dispatched", "item_id": str(second), "test_mode": False}
    await db.commit()

    # Sem confirmação do n8n por 2 h: volta para a fila e é liberado de novo (até 3 vezes),
    # sempre dentro da janela (10h, 12h, 14h, 16h).
    moment = TUESDAY_10H + timedelta(minutes=2)
    for attempt in (2, 3):
        moment += timedelta(hours=2, minutes=1)
        db.expire_all()
        out = await service.dispatch_due(db, moment)
        await db.commit()
        assert out["item_id"] == str(second), out
        db.expire_all()
        item = await db.get(ProspectItem, second)
        assert item is not None and item.attempts == attempt
    moment += timedelta(hours=2, minutes=1)
    db.expire_all()
    out = await service.dispatch_due(db, moment)  # 3ª vez sem resposta: falha
    await db.commit()
    assert out == {"status": "empty"}
    db.expire_all()
    item = await db.get(ProspectItem, second)
    assert item is not None and item.status == "failed"

    cleared = await logged_client.post(f"{BASE}/items/cancel-queued")
    assert cleared.json() == {"cancelled": 0}


async def test_settings_validation_and_permissions(logged_client: AsyncClient) -> None:
    res = await logged_client.put(f"{BASE}/settings", json={**SETTINGS, "test_mode": True})
    assert res.status_code == 422
    res = await logged_client.put(f"{BASE}/settings", json={**SETTINGS, "start_hour": 18})
    assert res.status_code == 422
    defaults = (await logged_client.get(f"{BASE}/settings")).json()
    assert defaults["paused"] is True
    assert defaults["test_mode"] is True


async def test_delete_niche_removes_automation(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    niche = await _setup(logged_client)
    dup = await logged_client.post(
        f"{BASE}/niches", json={"tag_id": niche["tag"]["id"], "name": "Outro"}
    )
    assert dup.status_code == 409
    res = await logged_client.patch(f"{BASE}/niches/{niche['id']}", json={"is_active": False})
    assert res.json()["is_active"] is False
    db.expire_all()
    automation = await db.get(Automation, uuid.UUID(niche["automation_id"]))
    assert automation is not None and automation.is_active is False
    assert (await logged_client.delete(f"{BASE}/niches/{niche['id']}")).status_code == 204
    db.expire_all()
    assert await db.get(Automation, uuid.UUID(niche["automation_id"])) is None
