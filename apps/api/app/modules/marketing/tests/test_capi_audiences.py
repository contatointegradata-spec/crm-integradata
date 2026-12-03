"""Pixel, Conversions API (eventos do CRM para a Meta) e públicos de remarketing."""

import hashlib
import json
import uuid
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.contacts.models import Contact
from app.modules.marketing import capi
from app.modules.marketing.models import MetaAudience, MetaCapiEvent
from app.modules.marketing.tests.fake_meta import FakeMeta
from app.modules.webhooks.service import contact_data, emit_event


def _sha(v: str) -> str:
    return hashlib.sha256(v.encode()).hexdigest()


async def _contact(client: AsyncClient, **extra: Any) -> dict[str, Any]:
    res = await client.post(
        "/api/v1/contacts",
        json={
            "name": "Maria da Silva",
            "city": "Patos de Minas",
            "state": "MG",
            "emails": [{"email": "Maria@Exemplo.com"}],
            "phones": [{"phone": "(34) 99999-0000"}],
            **extra,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _enable_pixel(client: AsyncClient, meta: FakeMeta) -> None:
    meta.on(
        "GET",
        "act_111/adspixels",
        {"data": [{"id": "771", "name": "Pixel do site", "last_fired_time": None}]},
    )
    pixels = await client.get("/api/v1/marketing/pixels")
    assert pixels.json()[0]["id"] == "771"
    res = await client.put(
        "/api/v1/marketing/pixel",
        json={"pixel_id": "771", "pixel_name": "Pixel do site", "capi_enabled": True},
    )
    assert res.status_code == 200, res.text
    assert res.json()["capi_enabled"] and "fbq('init', '771')" in res.json()["snippet"]


async def _emit(db: AsyncSession, event: str, contact_id: str, **extra: Any) -> None:
    contact = await db.get(Contact, uuid.UUID(contact_id))
    assert contact is not None
    await emit_event(db, event, {"contact": await contact_data(db, contact), **extra})
    await db.commit()


async def test_capi_sends_hashed_lead_and_purchase(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    await _enable_pixel(logged_client, meta)
    sent: list[dict[str, Any]] = []

    def receive(_: Any, params: dict[str, str]) -> dict[str, Any]:
        sent.extend(json.loads(params["data"]))
        return {"events_received": len(json.loads(params["data"]))}

    meta.on("POST", "771/events", receive)
    contact = await _contact(logged_client)
    await _emit(db, "lead.captured", contact["id"])
    await _emit(db, "lead.captured", contact["id"])  # repetido: não duplica
    await _emit(
        db,
        "opportunity.stage_changed",
        contact["id"],
        id=str(uuid.uuid4()),
        value="1500.00",
        stage={"kind": "won"},
        previous_stage={"kind": "open"},
    )
    result = await capi.send_pending(db)
    await db.commit()
    assert result["sent"] == 2
    lead, purchase = sent
    assert lead["event_name"] == "Lead" and lead["action_source"] == "system_generated"
    user = lead["user_data"]
    assert user["em"] == [_sha("maria@exemplo.com")]
    assert user["ph"] == [_sha("5534999990000")]
    assert user["fn"] == _sha("maria") and user["ln"] == _sha("silva")
    assert user["ct"] == _sha("patosdeminas") and user["st"] == _sha("mg")
    assert "Maria" not in json.dumps(lead)  # nada em texto puro
    assert purchase["event_name"] == "Purchase"
    assert purchase["custom_data"]["value"] == 1500.0
    assert purchase["custom_data"]["currency"] == "BRL"

    status = (await logged_client.get("/api/v1/marketing/pixel")).json()
    assert status["sent"] == 2 and status["pending"] == 0


async def test_capi_respects_opt_out_and_retries(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    await _enable_pixel(logged_client, meta)
    out = await _contact(logged_client, consent_status="opt_out")
    await _emit(db, "lead.captured", out["id"])
    assert await db.scalar(select(MetaCapiEvent)) is None

    ok = await _contact(
        logged_client,
        emails=[{"email": "joao@exemplo.com"}],
        phones=[{"phone": "(34) 98888-0000"}],
    )
    await _emit(db, "lead.qualified", ok["id"])
    meta.on("POST", "771/events", (500, {"error": {"code": 2, "message": "instável"}}))
    assert await capi.send_pending(db) == {"failed": 1}
    await db.commit()
    row = await db.scalar(select(MetaCapiEvent))
    assert row is not None and row.status == "pending" and row.attempts == 1
    assert row.event_name == "QualifiedLead" and row.last_error
    assert await capi.send_pending(db) == {}  # ainda esperando o próximo horário


async def test_capi_disabled_queues_nothing(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    contact = await _contact(logged_client)
    await _emit(db, "lead.captured", contact["id"])
    assert await db.scalar(select(MetaCapiEvent)) is None


async def test_create_pixel(logged_client: AsyncClient, meta: FakeMeta) -> None:
    meta.on("POST", "act_111/adspixels", {"id": "779"})
    res = await logged_client.post("/api/v1/marketing/pixels", json={"name": "Site"})
    assert res.status_code == 201 and res.json()["pixel_id"] == "779"
    test = await logged_client.post("/api/v1/marketing/pixel/test")
    assert test.status_code == 422 and test.json()["code"] == "test_code_required"


async def test_engagement_and_website_audiences(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    meta.on("POST", "act_111/customaudiences", {"id": "881"})
    res = await logged_client.post(
        "/api/v1/marketing/audiences",
        json={
            "kind": "instagram",
            "name": "Engajou no IG 60d",
            "event": "ig_business_profile_all",
            "retention_days": 60,
        },
    )
    assert res.status_code == 201, res.text
    params = next(p for m, path, p in meta.calls if path == "act_111/customaudiences")
    rule = json.loads(params["rule"])["inclusions"]["rules"][0]
    assert rule["event_sources"] == [{"id": "333", "type": "ig_business"}]
    assert rule["retention_seconds"] == 60 * 86400 and params["prefill"] == "true"

    too_long = await logged_client.post(
        "/api/v1/marketing/audiences",
        json={"kind": "website", "name": "Site", "event": "all", "retention_days": 200},
    )
    assert too_long.status_code == 422 and too_long.json()["code"] == "invalid_retention"
    no_pixel = await logged_client.post(
        "/api/v1/marketing/audiences",
        json={"kind": "website", "name": "Site", "event": "all", "retention_days": 30},
    )
    assert no_pixel.status_code == 409


async def test_customer_list_lookalike_sync_and_delete(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    tag = (await logged_client.post("/api/v1/tags", json={"name": "Clientes"})).json()
    await _contact(logged_client, tag_ids=[tag["id"]])
    await _contact(
        logged_client,
        name="Sem tag",
        emails=[{"email": "x@exemplo.com"}],
        phones=[{"phone": "(34) 97777-0000"}],
    )
    await _contact(
        logged_client,
        name="Saiu",
        consent_status="opt_out",
        tag_ids=[tag["id"]],
        emails=[{"email": "saiu@exemplo.com"}],
        phones=[{"phone": "(34) 96666-0000"}],
    )
    ids = iter(["882", "883"])
    meta.on("POST", "act_111/customaudiences", lambda r, p: {"id": next(ids)})
    meta.on("POST", "882/users", {"num_received": 1})
    res = await logged_client.post(
        "/api/v1/marketing/audiences",
        json={"kind": "customer_list", "name": "Clientes CRM", "tag_id": tag["id"]},
    )
    assert res.status_code == 201, res.text
    assert res.json()["last_upload_count"] == 1  # só quem tem a tag e não saiu
    upload = next(p for m, path, p in meta.calls if path == "882/users")
    payload = json.loads(upload["payload"])
    assert payload["schema"][0] == "EMAIL"
    assert payload["data"][0][0] == _sha("maria@exemplo.com")
    assert json.loads(upload["session"])["last_batch_flag"] is True

    res = await logged_client.post(
        "/api/v1/marketing/audiences",
        json={"kind": "lookalike", "name": "Parecidos 1%", "origin_id": "882", "ratio_pct": 1},
    )
    assert res.status_code == 201, res.text
    look = [p for m, path, p in meta.calls if path == "act_111/customaudiences"][-1]
    assert json.loads(look["lookalike_spec"]) == {
        "type": "similarity",
        "country": "BR",
        "ratio": 0.01,
    }

    meta.on(
        "GET",
        "act_111/customaudiences",
        {
            "data": [
                {
                    "id": "882",
                    "name": "Clientes CRM",
                    "subtype": "CUSTOM",
                    "approximate_count_lower_bound": 1000,
                },
                {"id": "887", "name": "Feito no Gerenciador", "subtype": "ENGAGEMENT"},
            ]
        },
    )
    synced = (await logged_client.post("/api/v1/marketing/audiences/sync")).json()
    by_id = {a["external_id"]: a for a in synced}
    assert set(by_id) == {"882", "887"}  # 883 sumiu na Meta
    assert by_id["882"]["size_lower"] == 1000 and by_id["882"]["created_in_crm"]
    assert by_id["887"]["kind"] == "other"

    meta.on("DELETE", "887", {"success": True})
    assert (await logged_client.delete("/api/v1/marketing/audiences/887")).status_code == 204
    assert await db.scalar(select(MetaAudience).where(MetaAudience.external_id == "887")) is None
