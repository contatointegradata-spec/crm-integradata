"""Clientes de tráfego: cada conta de marketing com a própria Meta, dados separados e relatório."""

import hashlib
import hmac
import json
import uuid
from decimal import Decimal
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.modules.marketing import accounts, service
from app.modules.marketing.models import MetaCampaign, MetaInsightDaily, MetaLeadEvent
from app.modules.marketing.tests.fake_meta import FakeMeta
from app.modules.marketing.tests.test_campaigns_posts import _png
from app.modules.marketing.tests.test_marketing import SECRET


async def _client_account(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> dict[str, Any]:
    """Cria a empresa, a conta de marketing e conecta a Meta dela (mesmo System User)."""
    company = (
        await logged_client.post("/api/v1/companies", json={"name": "Clínica Sorriso"})
    ).json()
    res = await logged_client.post("/api/v1/marketing/accounts", json={"company_id": company["id"]})
    assert res.status_code == 201, res.text
    account = res.json()
    assert account["name"] == "Clínica Sorriso" and not account["is_house"]
    assert account["alerts"][0]["code"] == "not_connected"

    meta.on("GET", "act_999", {"id": "act_999", "name": "Sorriso Ads", "currency": "BRL"})
    meta.on("GET", "555", {"id": "555", "name": "Clínica Sorriso", "access_token": "PAGE-2"})
    meta.on("POST", "555/subscribed_apps", {"success": True})
    with accounts.use_account(uuid.UUID(account["id"])):
        token, secret = await service.house_credentials(db)
        await service.connect(db, token, secret, transport=meta.transport)
        await service.select_assets(
            db, ad_account_id="act_999", page_id="555", transport=meta.transport
        )
    await db.commit()
    return account


async def test_client_account_is_isolated(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    listed = (await logged_client.get("/api/v1/marketing/accounts")).json()
    assert [(a["name"], a["is_house"]) for a in listed] == [("Integradata", True)]

    account = await _client_account(logged_client, meta, db)
    dup = await logged_client.post(
        "/api/v1/marketing/accounts", json={"company_id": account["company_id"]}
    )
    assert dup.status_code == 409
    headers = {"X-Marketing-Account": account["id"]}

    conn = (await logged_client.get("/api/v1/marketing/meta/connection", headers=headers)).json()
    assert conn["ad_account_id"] == "act_999" and conn["page_name"] == "Clínica Sorriso"
    house = (await logged_client.get("/api/v1/marketing/meta/connection")).json()
    assert house["ad_account_id"] == "act_111"

    # Campanhas e métricas: cada conta vê só a própria conta de anúncios.
    today = today_local()
    db.add_all(
        [
            MetaCampaign(external_id="C-HOUSE", ad_account_id="act_111", name="Casa", raw={}),
            MetaCampaign(
                external_id="C-CLI",
                ad_account_id="act_999",
                name="Sorriso Leads",
                effective_status="ACTIVE",
                raw={},
            ),
            MetaInsightDaily(
                day=today,
                campaign_external_id="C-CLI",
                spend=Decimal("50.00"),
                leads=5,
                actions={},
            ),
            MetaInsightDaily(
                day=today, campaign_external_id="C-HOUSE", spend=Decimal("7.00"), actions={}
            ),
        ]
    )
    await db.commit()
    cli = (await logged_client.get("/api/v1/marketing/campaigns", headers=headers)).json()
    assert [c["external_id"] for c in cli] == ["C-CLI"]
    own = (await logged_client.get("/api/v1/marketing/campaigns")).json()
    assert [c["external_id"] for c in own] == ["C-HOUSE"]
    other = await logged_client.get("/api/v1/marketing/campaigns/C-HOUSE", headers=headers)
    assert other.status_code == 404
    summary = (await logged_client.get("/api/v1/marketing/summary", headers=headers)).json()
    assert summary["totals"]["spend"] == "50.00" and summary["crm"]["leads"] == 0

    rows = {a["name"]: a for a in (await logged_client.get("/api/v1/marketing/accounts")).json()}
    row = rows["Clínica Sorriso"]
    assert row["spend"] == "50.00" and row["leads"] == 5 and row["cost_per_lead"] == "10.00"
    assert row["active_campaigns"] == 1 and row["monthly_fee"] == "0.00"
    assert rows["Integradata"]["spend"] == "7.00"

    # Mídia e publicações separadas.
    up = await logged_client.post(
        "/api/v1/marketing/media",
        content=_png(),
        headers={**headers, "Content-Type": "image/png", "X-Filename": "a.png"},
    )
    assert up.status_code == 201, up.text
    post = await logged_client.post(
        "/api/v1/marketing/posts",
        json={"caption": "Oi", "media_ids": [up.json()["id"]], "channels": ["facebook"]},
        headers=headers,
    )
    assert post.status_code == 201, post.text
    assert len((await logged_client.get("/api/v1/marketing/posts", headers=headers)).json()) == 1
    assert (await logged_client.get("/api/v1/marketing/posts")).json() == []
    stolen = await logged_client.post(
        "/api/v1/marketing/posts",
        json={"caption": "x", "media_ids": [up.json()["id"]], "channels": ["facebook"]},
    )
    assert stolen.status_code == 422  # mídia de outro cliente

    # O funil do CRM (CAPI, lista de contatos) é só da Integradata.
    capi = await logged_client.put(
        "/api/v1/marketing/pixel",
        json={"pixel_id": "771", "pixel_name": "P", "capi_enabled": True},
        headers=headers,
    )
    assert capi.status_code == 409 and capi.json()["code"] == "house_only"
    customers = await logged_client.post(
        "/api/v1/marketing/audiences",
        json={"kind": "customer_list", "name": "Clientes"},
        headers=headers,
    )
    assert customers.status_code == 409


async def test_client_lead_ads_stay_with_client(
    logged_client: AsyncClient, client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    account = await _client_account(logged_client, meta, db)
    meta.on(
        "GET",
        "L900",
        {
            "id": "L900",
            "campaign_id": "C-CLI",
            "campaign_name": "Sorriso Leads",
            "field_data": [
                {"name": "full_name", "values": ["Ana Souza"]},
                {"name": "phone_number", "values": ["+5534988887777"]},
            ],
        },
    )
    hook = await logged_client.post(
        "/api/v1/webhooks",
        json={
            "name": "n8n",
            "url": "https://n8n.exemplo.com/x",
            "events": ["marketing.client_lead"],
        },
    )
    assert hook.status_code == 201, hook.text
    body = json.dumps(
        {
            "object": "page",
            "entry": [
                {"id": "555", "changes": [{"field": "leadgen", "value": {"leadgen_id": "L900"}}]}
            ],
        }
    ).encode()
    sig = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    res = await client.post(
        "/api/v1/marketing/meta/webhook",
        content=body,
        headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
    )
    assert res.status_code == 200, res.text

    # Não vira contato da Integradata.
    assert (await logged_client.get("/api/v1/contacts")).json()["items"] == []
    event = await db.scalar(select(MetaLeadEvent).where(MetaLeadEvent.leadgen_id == "L900"))
    assert event is not None and str(event.account_id) == account["id"]
    leads = (await logged_client.get(f"/api/v1/marketing/accounts/{account['id']}/leads")).json()
    assert leads[0]["name"] == "Ana Souza" and leads[0]["phone"] == "+5534988887777"
    deliveries = (
        await logged_client.get(f"/api/v1/webhooks/{hook.json()['id']}/deliveries")
    ).json()
    items = deliveries["items"] if isinstance(deliveries, dict) else deliveries
    assert items[0]["event"] == "marketing.client_lead"


async def test_report_link_pdf_and_archive(
    logged_client: AsyncClient, client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    account = await _client_account(logged_client, meta, db)
    base = f"/api/v1/marketing/accounts/{account['id']}"
    link = await logged_client.post(f"{base}/report-link")
    assert link.status_code == 200
    path = "/api/v1" + link.json()["url"].split("/api/v1", 1)[1]
    page = await client.get(path)
    assert page.status_code == 200 and "Clínica Sorriso" in page.text
    assert "Integradata Ads" not in page.text
    assert (await client.get("/api/v1/marketing/report/curto")).status_code == 404

    pdf = await logged_client.get(f"{base}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    assert (await logged_client.delete(f"{base}/report-link")).status_code == 204
    assert (await client.get(path)).status_code == 404

    archived = await logged_client.patch(base, json={"archived": True})
    assert archived.status_code == 200 and archived.json()["archived"]
    names = [a["name"] for a in (await logged_client.get("/api/v1/marketing/accounts")).json()]
    assert names == ["Integradata"]
    house = next(
        a for a in (await logged_client.get("/api/v1/marketing/accounts")).json() if a["is_house"]
    )
    blocked = await logged_client.patch(
        f"/api/v1/marketing/accounts/{house['id']}", json={"archived": True}
    )
    assert blocked.status_code == 409
