"""Vendas: webhooks da Kiwify e da Shopify viram contato + oportunidade ganha."""

import base64
import hashlib
import hmac
import json
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.contacts.models import Contact, ContactEmail
from app.modules.opportunities.models import Opportunity
from app.modules.sales.models import SalesChannel

KIWIFY_SECRET = "kiwi-token-123"
SHOPIFY_SECRET = "shpss_test_secret"

KIWIFY_PAID = {
    "order_id": "kw-1",
    "order_ref": "AbC123",
    "order_status": "paid",
    "webhook_event_type": "order_approved",
    "payment_method": "pix",
    "approved_date": "2026-12-04 10:00",
    "Product": {"product_id": "p1", "product_name": "Curso Tráfego Pago"},
    "Customer": {
        "full_name": "Maria Compradora",
        "email": "maria@example.com",
        "mobile": "+5534999991111",
        "city": "Patos de Minas",
        "state": "MG",
    },
    "Commissions": {"charge_amount": "19700", "currency": "BRL"},
    "TrackingParameters": {"utm_source": "facebook", "utm_campaign": "curso", "src": None},
}


def _kiwify_sig(body: bytes) -> str:
    return hmac.new(KIWIFY_SECRET.encode(), body, hashlib.sha1).hexdigest()


def _shopify_sig(body: bytes) -> str:
    return base64.b64encode(
        hmac.new(SHOPIFY_SECRET.encode(), body, hashlib.sha256).digest()
    ).decode()


async def _post_kiwify(client: AsyncClient, payload: dict[str, Any], sig: str | None = None) -> Any:
    body = json.dumps(payload).encode()
    return await client.post(
        "/api/v1/sales/webhook/kiwify",
        params={"signature": sig or _kiwify_sig(body)},
        content=body,
        headers={"content-type": "application/json"},
    )


async def _setup(logged_client: AsyncClient) -> None:
    res = await logged_client.put(
        "/api/v1/sales/channels/kiwify", json={"secret": KIWIFY_SECRET, "send_capi": True}
    )
    assert res.status_code == 200, res.text
    assert res.json()["configured"] and res.json()["secret_hint"] == "-123"
    assert res.json()["webhook_url"].endswith("/api/v1/sales/webhook/kiwify")


async def test_kiwify_requires_config_and_signature(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    not_configured = await _post_kiwify(logged_client, KIWIFY_PAID)
    assert not_configured.status_code == 404
    await _setup(logged_client)
    bad = await _post_kiwify(logged_client, KIWIFY_PAID, sig="0" * 40)
    assert bad.status_code == 401
    # O segredo fica criptografado no banco.
    channel = await db.scalar(select(SalesChannel))
    assert channel is not None and KIWIFY_SECRET not in (channel.secret_enc or "")


async def test_kiwify_sale_creates_customer_and_won_opportunity(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    await _setup(logged_client)
    res = await _post_kiwify(logged_client, KIWIFY_PAID)
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "paid"

    contact = await db.scalar(
        select(Contact).join(ContactEmail).where(ContactEmail.email == "maria@example.com")
    )
    assert contact is not None and contact.status == "customer"
    assert "cliente-kiwify" in {t.name for t in contact.tags}
    opp = await db.scalar(select(Opportunity).where(Opportunity.contact_id == contact.id))
    assert opp is not None and opp.status == "won" and str(opp.value) == "197.00"
    assert opp.source == "Kiwify"
    opp_id = opp.id

    # O mesmo webhook de novo não duplica nada.
    again = await _post_kiwify(logged_client, KIWIFY_PAID)
    assert again.status_code == 200
    db.expire_all()
    opps = (await db.execute(select(Opportunity))).scalars().all()
    assert len(opps) == 1

    page = (await logged_client.get("/api/v1/sales/orders")).json()
    assert page["items"][0]["amount"] == "197.00"
    assert page["items"][0]["tracking"] == {"utm_source": "facebook", "utm_campaign": "curso"}
    summary = (await logged_client.get("/api/v1/sales/summary")).json()
    assert summary["paid_count"] == 1 and summary["paid_total"] == "197.00"

    # Reembolso: a oportunidade vai para Perdido.
    refund = {**KIWIFY_PAID, "order_status": "refunded", "webhook_event_type": "order_refunded"}
    res = await _post_kiwify(logged_client, refund)
    assert res.json()["status"] == "refunded"
    db.expire_all()
    opp = await db.get(Opportunity, opp_id)
    assert opp is not None and opp.status == "lost" and "Reembolso" in (opp.lost_reason or "")


async def test_kiwify_abandoned_cart_creates_lead(
    logged_client: AsyncClient, db: AsyncSession
) -> None:
    await _setup(logged_client)
    cart = {
        "id": "cart-9",
        "name": "João Quase",
        "email": "joao@example.com",
        "phone": "34988887777",
        "product_name": "Curso Tráfego Pago",
        "checkout_link": "https://pay.kiwify.com.br/abc",
        "status": "abandoned",
    }
    res = await _post_kiwify(logged_client, cart)
    assert res.status_code == 200, res.text
    contact = await db.scalar(
        select(Contact).join(ContactEmail).where(ContactEmail.email == "joao@example.com")
    )
    assert contact is not None and contact.status == "lead"
    assert "carrinho-abandonado" in {t.name for t in contact.tags}
    assert await db.scalar(select(Opportunity).where(Opportunity.contact_id == contact.id)) is None


async def test_shopify_paid_order(logged_client: AsyncClient, db: AsyncSession) -> None:
    res = await logged_client.put(
        "/api/v1/sales/channels/shopify",
        json={"secret": SHOPIFY_SECRET, "shop_domain": "https://Loja.myshopify.com/"},
    )
    assert res.status_code == 200 and res.json()["shop_domain"] == "loja.myshopify.com"
    order = {
        "id": 5551,
        "name": "#1001",
        "email": "ana@example.com",
        "total_price": "349.90",
        "currency": "BRL",
        "financial_status": "paid",
        "customer": {"first_name": "Ana", "last_name": "Loja", "phone": "+5534977776666"},
        "line_items": [{"title": "Camiseta", "quantity": 2}],
        "landing_site": "/?utm_source=instagram&utm_medium=paid",
    }
    body = json.dumps(order).encode()

    def headers(topic: str, shop: str = "loja.myshopify.com", sig: str | None = None) -> dict:
        return {
            "content-type": "application/json",
            "x-shopify-topic": topic,
            "x-shopify-shop-domain": shop,
            "x-shopify-hmac-sha256": sig or _shopify_sig(body),
        }

    bad = await logged_client.post(
        "/api/v1/sales/webhook/shopify", content=body, headers=headers("orders/paid", sig="x")
    )
    assert bad.status_code == 401
    other = await logged_client.post(
        "/api/v1/sales/webhook/shopify",
        content=body,
        headers=headers("orders/paid", shop="outra.myshopify.com"),
    )
    assert other.status_code == 403
    ignored = await logged_client.post(
        "/api/v1/sales/webhook/shopify", content=body, headers=headers("products/update")
    )
    assert ignored.status_code == 200 and ignored.json()["ignored"] == "products/update"

    ok = await logged_client.post(
        "/api/v1/sales/webhook/shopify", content=body, headers=headers("orders/paid")
    )
    assert ok.status_code == 200, ok.text
    item = (await logged_client.get("/api/v1/sales/orders?provider=shopify")).json()["items"][0]
    assert item["reference"] == "#1001" and item["product"] == "2x Camiseta"
    assert item["tracking"] == {"utm_source": "instagram", "utm_medium": "paid"}
    contact = await db.scalar(
        select(Contact).join(ContactEmail).where(ContactEmail.email == "ana@example.com")
    )
    assert contact is not None and contact.name == "Ana Loja"
    opp = await db.scalar(select(Opportunity).where(Opportunity.contact_id == contact.id))
    assert opp is not None and opp.status == "won" and str(opp.value) == "349.90"
