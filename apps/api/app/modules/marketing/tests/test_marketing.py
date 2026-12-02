import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.crypto import decrypt
from app.modules.marketing import service
from app.modules.marketing.meta.client import MetaClient, MetaError, translate_error
from app.modules.marketing.models import MetaCampaign, MetaConnection, MetaInsightDaily
from app.modules.marketing.tests.fake_meta import FakeMeta, standard_meta

TOKEN = "EAAB" + "x" * 40
SECRET = "app-secret-123"


async def _connect(db: AsyncSession, meta: FakeMeta) -> MetaConnection:
    conn, _ = await service.connect(db, TOKEN, SECRET, transport=meta.transport)
    await service.select_assets(
        db, ad_account_id="act_111", page_id="222", transport=meta.transport
    )
    await db.commit()
    return conn


def test_error_translation() -> None:
    assert translate_error({"error": {"code": 190}}, 400).code == "meta_token_invalid"
    assert translate_error({"error": {"code": 17}}, 400).status_code == 429
    assert translate_error({"error": {"code": 200, "message": "x"}}, 403).code == "meta_permission"
    err = translate_error({"error": {"code": 100, "error_user_msg": "Orçamento baixo"}}, 400)
    assert err.status_code == 422 and "Orçamento baixo" in err.message


def test_budget_and_lead_mapping() -> None:
    assert service.from_minor("5000") == Decimal("50.00")
    assert service.to_minor(Decimal("12.34")) == 1234
    payload = service.lead_payload(
        {
            "id": "L1",
            "platform": "ig",
            "campaign_id": "C1",
            "campaign_name": "Leads Dez",
            "field_data": [
                {"name": "full_name", "values": ["Ana Souza"]},
                {"name": "phone_number", "values": ["+5534999990000"]},
                {"name": "qual_seu_negocio", "values": ["Clínica"]},
            ],
        }
    )
    assert payload["name"] == "Ana Souza" and payload["phone"] == "+5534999990000"
    assert payload["utm_source"] == "instagram" and payload["utm_id"] == "C1"
    assert "Qual seu negocio: Clínica" in payload["message"]
    assert payload["external_id"] == "meta:L1"


async def test_appsecret_proof_is_sent() -> None:
    meta = standard_meta()
    async with MetaClient(TOKEN, app_secret=SECRET, transport=meta.transport) as client:
        await client.get("me")
    params = meta.calls[0][2]
    assert "access_token" not in params
    expected = hmac.new(SECRET.encode(), TOKEN.encode(), hashlib.sha256).hexdigest()
    assert params["appsecret_proof"] == expected


async def test_connect_and_select_assets(db: AsyncSession) -> None:
    meta = standard_meta()
    conn = await _connect(db, meta)
    assert decrypt(conn.access_token_enc) == TOKEN
    assert conn.access_token_enc != TOKEN  # criptografado no banco
    assert conn.permissions == ["ads_management", "ads_read"]
    assert conn.ad_account_id == "act_111" and conn.currency == "BRL"
    assert conn.page_name == "Integradata" and conn.ig_username == "integradata"
    assert conn.page_token_enc and decrypt(conn.page_token_enc) == "PAGE-TOKEN"
    assert conn.leadgen_subscribed
    # A fonte de captura do Lead Ads é criada na conexão.
    source = await service.ensure_lead_source(db)
    assert source.slug == "meta-lead-ads"


async def test_invalid_token_is_translated(db: AsyncSession) -> None:
    meta = FakeMeta()
    meta.on("GET", "me", (400, {"error": {"code": 190, "message": "Session expired"}}))
    with pytest.raises(MetaError) as exc:
        await service.connect(db, TOKEN, None, transport=meta.transport)
    assert exc.value.code == "meta_token_invalid" and exc.value.status_code == 401


def _sync_routes(meta: FakeMeta) -> None:
    today = today_local()
    meta.on(
        "GET",
        "act_111/campaigns",
        {
            "data": [
                {
                    "id": "C1",
                    "name": "Leads Dezembro",
                    "objective": "OUTCOME_LEADS",
                    "status": "ACTIVE",
                    "effective_status": "ACTIVE",
                    "daily_budget": "5000",
                    "created_time": "2026-11-01T10:00:00-0300",
                }
            ]
        },
    )
    meta.on(
        "GET",
        "act_111/adsets",
        {"data": [{"id": "S1", "name": "Patos de Minas 25-55", "campaign_id": "C1"}]},
    )
    meta.on(
        "GET",
        "act_111/ads",
        {"data": [{"id": "A1", "name": "Anúncio 1", "adset_id": "S1", "campaign_id": "C1"}]},
    )
    meta.on(
        "GET",
        "act_111/insights",
        {
            "data": [
                {
                    "campaign_id": "C1",
                    "date_start": (today - timedelta(days=1)).isoformat(),
                    "spend": "40.00",
                    "impressions": "2000",
                    "reach": "1500",
                    "clicks": "60",
                    "inline_link_clicks": "40",
                    "actions": [{"action_type": "lead", "value": "4"}],
                },
                {
                    "campaign_id": "C1",
                    "date_start": today.isoformat(),
                    "spend": "10.00",
                    "impressions": "500",
                    "reach": "400",
                    "clicks": "10",
                    "inline_link_clicks": "10",
                    "actions": [
                        {"action_type": "lead", "value": "1"},
                        {"action_type": "onsite_conversion.lead_grouped", "value": "1"},
                    ],
                },
            ]
        },
    )


async def test_sync_is_idempotent_and_summary(db: AsyncSession, logged_client: AsyncClient) -> None:
    meta = standard_meta()
    _sync_routes(meta)
    await _connect(db, meta)
    first = await service.sync(db, transport=meta.transport)
    await service.sync(db, transport=meta.transport)
    await db.commit()
    assert first == {"campaigns": 1, "adsets": 1, "ads": 1, "insight_days": 2}
    assert len((await db.execute(select(MetaCampaign))).scalars().all()) == 1
    assert len((await db.execute(select(MetaInsightDaily))).scalars().all()) == 2
    campaign = await db.scalar(select(MetaCampaign))
    assert campaign is not None and campaign.daily_budget == Decimal("50.00")

    # Um lead do site com utm_id da campanha entra na atribuição pelo CRM.
    src = await logged_client.post("/api/v1/capture/sources", json={"name": "Site", "slug": "site"})
    res = await logged_client.post(
        "/api/v1/capture/webhook/site",
        json={"name": "Bia", "phone": "34988887777", "utm_source": "instagram", "utm_id": "C1"},
        headers={"X-Capture-Token": src.json()["token"]},
    )
    assert res.status_code == 201, res.text

    data = (await logged_client.get("/api/v1/marketing/summary")).json()
    totals = data["totals"]
    assert totals["spend"] == "50.00" and totals["leads"] == 5
    assert totals["cost_per_lead"] == "10.00"
    assert totals["ctr"] == 2.0  # 50 cliques no link / 2500 impressões
    assert data["crm"]["leads"] == 1 and data["crm"]["cpl"] == "50.00"
    row = data["campaigns"][0]
    assert row["name"] == "Leads Dezembro" and row["crm"]["leads"] == 1
    assert len(data["days"]) == 30


async def test_connection_endpoint_hides_secrets(
    db: AsyncSession, logged_client: AsyncClient
) -> None:
    empty = (await logged_client.get("/api/v1/marketing/meta/connection")).json()
    assert empty["connected"] is False and empty["graph_version"] == "v27.0"
    await _connect(db, standard_meta())
    data = (await logged_client.get("/api/v1/marketing/meta/connection")).json()
    assert data["connected"] and data["ad_account_name"] == "Integradata Ads"
    assert data["webhook_url"].endswith("/api/v1/marketing/meta/webhook")
    assert data["verify_token"]
    text = json.dumps(data)
    assert TOKEN not in text and SECRET not in text and "PAGE-TOKEN" not in text
    missing = [p["name"] for p in data["permissions"] if not p["granted"]]
    assert "leads_retrieval" in missing


async def test_leadgen_webhook(
    db: AsyncSession, logged_client: AsyncClient, client: AsyncClient, monkeypatch: Any
) -> None:
    meta = standard_meta()
    conn = await _connect(db, meta)
    meta.on(
        "GET",
        "L777",
        {
            "id": "L777",
            "platform": "fb",
            "campaign_id": "C1",
            "campaign_name": "Leads Dezembro",
            "ad_name": "Anúncio 1",
            "field_data": [
                {"name": "full_name", "values": ["Carlos Lima"]},
                {"name": "email", "values": ["carlos@exemplo.com"]},
            ],
        },
    )
    original = service.client_for
    monkeypatch.setattr(service, "client_for", lambda c, t=None: original(c, meta.transport))

    verify = await client.get(
        "/api/v1/marketing/meta/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": conn.verify_token,
            "hub.challenge": "1158201444",
        },
    )
    assert verify.status_code == 200 and verify.text == "1158201444"
    bad = await client.get(
        "/api/v1/marketing/meta/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "x", "hub.challenge": "1"},
    )
    assert bad.status_code == 403

    body = json.dumps(
        {
            "object": "page",
            "entry": [
                {"id": "222", "changes": [{"field": "leadgen", "value": {"leadgen_id": "L777"}}]}
            ],
        }
    ).encode()
    sig = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    unsigned = await client.post("/api/v1/marketing/meta/webhook", content=body)
    assert unsigned.status_code == 401
    for _ in range(2):  # a Meta pode repetir: não duplica
        res = await client.post(
            "/api/v1/marketing/meta/webhook",
            content=body,
            headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
        )
        assert res.status_code == 200, res.text

    contacts = (await logged_client.get("/api/v1/contacts")).json()["items"]
    assert [c["name"] for c in contacts] == ["Carlos Lima"]
    events = (await logged_client.get("/api/v1/capture/events")).json()["items"]
    assert len(events) == 1
    assert events[0]["source_slug"] == "meta-lead-ads"
    assert events[0]["tracking"]["utm_id"] == "C1"
