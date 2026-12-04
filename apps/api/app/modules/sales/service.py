"""Vendas da Kiwify e da Shopify (ADR-060).

Fluxo de cada webhook:
1. Confere a assinatura (Kiwify: HMAC-SHA1 do corpo com o token, no parâmetro `signature`;
   Shopify: HMAC-SHA256 em base64 no header `X-Shopify-Hmac-Sha256`).
2. Normaliza o pedido (`OrderData`) e grava/atualiza `sales_orders` (um registro por pedido).
3. Acha ou cria o contato (por e-mail/telefone) e aplica a tag da plataforma.
4. Venda aprovada: cria a oportunidade e move para a etapa **Ganho**. Isso dispara o evento
   `opportunity.stage_changed`, que já manda `Purchase` para a Meta (CAPI) e alimenta os
   relatórios. Reembolso/chargeback: move a oportunidade para **Perdido**.
5. Emite `sale.paid`, `sale.refunded` ou `sale.abandoned` (webhooks de saída e n8n).
"""

import base64
import hashlib
import hmac
import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt
from app.core.errors import AppError
from app.core.text import normalize_email_address, normalize_phone
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.contacts import service as contacts_service
from app.modules.contacts.models import Contact, ContactEmail, ContactPhone
from app.modules.contacts.schemas import ContactIn, EmailIn, PhoneIn
from app.modules.opportunities import service as opp_service
from app.modules.opportunities.models import Opportunity
from app.modules.opportunities.schemas import MoveIn, OpportunityIn
from app.modules.pipelines.models import Stage
from app.modules.sales.models import SalesChannel, SalesOrder
from app.modules.tags.service import resolve_tags
from app.modules.webhooks.service import contact_data, emit_event

logger = logging.getLogger(__name__)

LABEL = {"kiwify": "Kiwify", "shopify": "Shopify"}
STATUS_LABEL = {
    "paid": "Venda aprovada",
    "pending": "Aguardando pagamento",
    "refunded": "Reembolso",
    "abandoned": "Carrinho abandonado",
    "canceled": "Pedido cancelado",
}


@dataclass
class OrderData:
    external_id: str
    status: str
    event: str
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    product: str | None = None
    amount: Decimal | None = None
    currency: str = "BRL"
    payment_method: str | None = None
    reference: str | None = None
    checkout_url: str | None = None
    city: str | None = None
    state: str | None = None
    occurred_at: datetime | None = None
    tracking: dict[str, Any] = field(default_factory=dict)


# --- Assinaturas ------------------------------------------------------------------------------


def verify_kiwify(secret: str, body: bytes, signature: str | None) -> bool:
    expected = hmac.new(secret.encode(), body, hashlib.sha1).hexdigest()
    return bool(signature) and hmac.compare_digest(expected, (signature or "").strip().lower())


def verify_shopify(secret: str, body: bytes, header: str | None) -> bool:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    expected = base64.b64encode(digest).decode()
    return bool(header) and hmac.compare_digest(expected, (header or "").strip())


# --- Normalização -----------------------------------------------------------------------------


def _money(value: Any, *, cents: bool = False) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    return (amount / 100 if cents else amount).quantize(Decimal("0.01"))


def _when(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


KIWIFY_STATUS = {
    "paid": "paid",
    "approved": "paid",
    "order_approved": "paid",
    "waiting_payment": "pending",
    "billet_created": "pending",
    "pix_created": "pending",
    "refunded": "refunded",
    "order_refunded": "refunded",
    "chargedback": "refunded",
    "chargeback": "refunded",
    "refused": "canceled",
    "order_rejected": "canceled",
    "canceled": "canceled",
    "abandoned": "abandoned",
    "abandoned_cart": "abandoned",
}


def parse_kiwify(p: dict[str, Any]) -> OrderData:
    """Pedido da Kiwify (venda, reembolso, Pix/boleto gerado) ou carrinho abandonado."""
    if not p.get("order_id"):
        # Carrinho abandonado: payload plano, sem order_id.
        if not p.get("id") or not (p.get("email") or p.get("phone")):
            raise AppError(422, "invalid_payload", "Webhook da Kiwify sem pedido nem carrinho.")
        return OrderData(
            external_id=f"cart:{p['id']}",
            status="abandoned",
            event="abandoned_cart",
            name=p.get("name"),
            email=p.get("email"),
            phone=p.get("phone"),
            product=p.get("product_name"),
            checkout_url=p.get("checkout_link"),
            occurred_at=_when(p.get("created_at")),
        )
    event = str(p.get("webhook_event_type") or p.get("order_status") or "")
    status = KIWIFY_STATUS.get(event) or KIWIFY_STATUS.get(str(p.get("order_status") or ""))
    customer = p.get("Customer") or {}
    product = p.get("Product") or {}
    commissions = p.get("Commissions") or {}
    tracking = {k: v for k, v in (p.get("TrackingParameters") or {}).items() if v}
    return OrderData(
        external_id=str(p["order_id"]),
        status=status or "pending",
        event=event or "order",
        name=customer.get("full_name") or customer.get("first_name"),
        email=customer.get("email"),
        phone=customer.get("mobile") or customer.get("phone"),
        city=customer.get("city"),
        state=customer.get("state"),
        product=product.get("product_name"),
        amount=_money(commissions.get("charge_amount"), cents=True)
        or _money(commissions.get("product_base_price"), cents=True),
        currency=str(commissions.get("currency") or "BRL")[:3],
        payment_method=p.get("payment_method"),
        reference=p.get("order_ref"),
        occurred_at=_when(p.get("approved_date") or p.get("updated_at") or p.get("created_at")),
        tracking=tracking,
    )


def parse_shopify(topic: str, p: dict[str, Any]) -> OrderData:
    """Pedido da Shopify: orders/create, orders/paid, orders/cancelled, refunds/create."""
    if topic == "refunds/create":
        if not p.get("order_id"):
            raise AppError(422, "invalid_payload", "Reembolso da Shopify sem order_id.")
        return OrderData(external_id=str(p["order_id"]), status="refunded", event=topic)
    if not p.get("id"):
        raise AppError(422, "invalid_payload", "Pedido da Shopify sem id.")
    customer = p.get("customer") or {}
    address = p.get("billing_address") or p.get("shipping_address") or {}
    name = " ".join(
        x for x in [customer.get("first_name"), customer.get("last_name")] if x
    ) or address.get("name")
    items = p.get("line_items") or []
    product = ", ".join(
        f"{i.get('quantity', 1)}x {i.get('title')}"
        if i.get("quantity", 1) > 1
        else str(i.get("title"))
        for i in items
        if i.get("title")
    )
    financial = p.get("financial_status")
    if topic == "orders/cancelled" or p.get("cancelled_at"):
        status = "canceled"
    elif financial in ("refunded",):
        status = "refunded"
    elif topic == "orders/paid" or financial == "paid":
        status = "paid"
    else:
        status = "pending"
    landing = str(p.get("landing_site") or "")
    tracking: dict[str, Any] = {}
    if "?" in landing:
        from urllib.parse import parse_qsl, urlsplit

        tracking = {k: v for k, v in parse_qsl(urlsplit(landing).query) if k.startswith("utm_")}
    return OrderData(
        external_id=str(p["id"]),
        status=status,
        event=topic,
        name=name or None,
        email=p.get("email") or customer.get("email"),
        phone=p.get("phone") or customer.get("phone") or address.get("phone"),
        city=address.get("city"),
        state=address.get("province_code"),
        product=product[:300] or None,
        amount=_money(p.get("total_price")),
        currency=str(p.get("currency") or "BRL")[:3],
        payment_method=", ".join(p.get("payment_gateway_names") or []) or None,
        reference=p.get("name"),
        occurred_at=_when(p.get("processed_at") or p.get("created_at")),
        tracking=tracking,
    )


# --- Canais (configuração) --------------------------------------------------------------------


def webhook_url(provider: str) -> str:
    base = get_settings().public_url.rstrip("/")
    return f"{base}/api/v1/sales/webhook/{provider}"


async def get_channel(db: AsyncSession, provider: str) -> SalesChannel | None:
    return await db.scalar(select(SalesChannel).where(SalesChannel.provider == provider))


async def save_channel(db: AsyncSession, provider: str, values: dict[str, Any]) -> SalesChannel:
    channel = await get_channel(db, provider)
    if channel is None:
        channel = SalesChannel(provider=provider)
        db.add(channel)
    secret = values.pop("secret", None)
    if secret:
        channel.secret_enc = encrypt(secret.strip())
        channel.secret_hint = secret.strip()[-4:]
    for key, value in values.items():
        setattr(channel, key, value)
    if provider == "shopify" and channel.shop_domain:
        channel.shop_domain = (
            channel.shop_domain.strip().lower().removeprefix("https://").strip("/")
        )
    await db.flush()
    return channel


def secret_of(channel: SalesChannel | None) -> str | None:
    if channel is None or not channel.is_active or not channel.secret_enc:
        return None
    return decrypt(channel.secret_enc)


# --- Processamento ----------------------------------------------------------------------------


async def _actor(db: AsyncSession) -> User:
    admin = await db.scalar(
        select(User)
        .where(User.role == "admin", User.is_active.is_(True), User.deleted_at.is_(None))
        .order_by(User.created_at)
        .limit(1)
    )
    if admin is None:
        raise AppError(422, "no_owner", "Não há administrador ativo para receber as vendas.")
    return admin


async def _contact(db: AsyncSession, data: OrderData, provider: str, actor: User) -> Contact:
    email = normalize_email_address(data.email or "") if data.email else None
    phone = normalize_phone(data.phone or "") if data.phone else None
    if not (email or phone):
        raise AppError(422, "no_contact_data", "Pedido sem e-mail nem telefone do comprador.")
    tag_name = "carrinho-abandonado" if data.status == "abandoned" else f"cliente-{provider}"
    tags = await resolve_tags(db, names=[tag_name])
    found = await contacts_service.find_by_emails_or_phones(
        db, [email] if email else [], [phone] if phone else []
    )
    if found:
        contact = found[0]
        if email and all(e.email != email for e in contact.emails):
            contact.emails.append(ContactEmail(email=email, is_primary=not contact.emails))
        if phone and all(p.phone != phone for p in contact.phones):
            contact.phones.append(
                ContactPhone(phone=phone, is_whatsapp=True, is_primary=not contact.phones)
            )
        current = {t.id for t in contact.tags}
        contact.tags.extend(t for t in tags if t.id not in current)
        contact.search_text = contacts_service.build_search_text(contact)
        await db.flush()
        return contact
    return await contacts_service.create_contact(
        db,
        ContactIn(
            name=(data.name or email or phone or "Cliente")[:200],
            status="customer" if data.status == "paid" else "lead",
            source=LABEL[provider],
            owner_id=actor.id,
            city=data.city,
            state=data.state if data.state and len(data.state) == 2 else None,
            emails=[EmailIn(email=email, is_primary=True)] if email else [],
            phones=[PhoneIn(phone=phone, is_whatsapp=True, is_primary=True)] if phone else [],
            tag_ids=[t.id for t in tags],
        ),
        actor,
        allow_duplicate=True,
    )


async def _stage(db: AsyncSession, pipeline_id: uuid.UUID, kind: str) -> Stage | None:
    return await db.scalar(
        select(Stage)
        .where(Stage.pipeline_id == pipeline_id, Stage.kind == kind)
        .order_by(Stage.position)
        .limit(1)
    )


async def _win(
    db: AsyncSession,
    order: SalesOrder,
    contact: Contact,
    channel: SalesChannel | None,
    actor: User,
) -> Opportunity:
    provider = LABEL[order.provider]
    opp = await opp_service.create_opportunity(
        db,
        OpportunityIn(
            title=f"{order.product or 'Venda'} · {provider}"[:200],
            contact_id=contact.id,
            company_id=contact.company_id,
            owner_id=actor.id,
            pipeline_id=channel.pipeline_id if channel else None,
            value=order.amount,
            source=provider,
            notes=f"Pedido {order.reference or order.external_id} ({provider}).",
        ),
        actor,
    )
    won = await _stage(db, opp.pipeline_id, "won")
    if won is not None:
        await opp_service.move_opportunity(db, opp, MoveIn(stage_id=won.id), actor)
        if channel is not None and not channel.send_capi:
            # O pixel da plataforma já manda a compra: tira a cópia do CRM da fila da CAPI.
            from app.modules.marketing.models import MetaCapiEvent

            await db.execute(
                delete(MetaCapiEvent).where(MetaCapiEvent.event_id == f"crm:purchase:{opp.id}")
            )
    return opp


async def _lose(db: AsyncSession, order: SalesOrder, actor: User) -> None:
    if order.opportunity_id is None:
        return
    opp = await db.get(Opportunity, order.opportunity_id)
    if opp is None or opp.deleted_at is not None or opp.status == "lost":
        return
    lost = await _stage(db, opp.pipeline_id, "lost")
    if lost is not None:
        reason = f"Reembolso na {LABEL[order.provider]}"
        await opp_service.move_opportunity(
            db, opp, MoveIn(stage_id=lost.id, lost_reason=reason), actor
        )


async def process(
    db: AsyncSession, provider: str, data: OrderData, raw: dict[str, Any]
) -> tuple[SalesOrder, bool]:
    """Aplica um webhook. Devolve (pedido, mudou_status). Quem chama faz commit."""
    channel = await get_channel(db, provider)
    actor = await _actor(db)
    order = await db.scalar(
        select(SalesOrder).where(
            SalesOrder.provider == provider, SalesOrder.external_id == data.external_id
        )
    )
    previous = order.status if order else None
    now = datetime.now(UTC)
    if order is None:
        order = SalesOrder(provider=provider, external_id=data.external_id, status=data.status)
        db.add(order)
    # Um reembolso da Shopify chega sem dados do cliente: mantém o que já tínhamos.
    for attr in (
        "reference",
        "product",
        "amount",
        "payment_method",
        "checkout_url",
    ):
        value = getattr(data, attr)
        if value is not None:
            setattr(order, attr, value)
    if data.name:
        order.customer_name = data.name[:200]
    if data.email:
        order.email = data.email[:320]
    if data.phone:
        order.phone = data.phone[:30]
    order.currency = data.currency or order.currency or "BRL"
    order.tracking = data.tracking or order.tracking or {}
    order.raw = raw
    order.last_event = data.event[:60]
    order.occurred_at = data.occurred_at or order.occurred_at or now
    # Uma venda aprovada não volta para "aguardando" nem vira "carrinho abandonado".
    if not (previous == "paid" and data.status in ("pending", "abandoned")):
        order.status = data.status
    if channel is not None:
        channel.last_event_at = now
    await db.flush()

    changed = order.status != previous
    if not changed:
        return order, False

    if order.contact_id is None:
        contact = await _contact(
            db,
            OrderData(
                external_id=order.external_id,
                status=order.status,
                event=data.event,
                name=order.customer_name,
                email=order.email,
                phone=order.phone,
                city=data.city,
                state=data.state,
            ),
            provider,
            actor,
        )
        order.contact_id = contact.id
    else:
        contact = await db.get(Contact, order.contact_id)  # type: ignore[assignment]
        if contact is None:
            return order, True

    if order.status == "paid":
        if contact.status != "customer":
            contact.status = "customer"
        if order.opportunity_id is None:
            opp = await _win(db, order, contact, channel, actor)
            order.opportunity_id = opp.id
    elif order.status == "refunded":
        await _lose(db, order, actor)

    amount = f" — R$ {order.amount}" if order.amount is not None else ""
    await log_system_event(
        db,
        f"{STATUS_LABEL[order.status]} ({LABEL[provider]}): {order.product or 'pedido'}{amount}",
        contact_id=contact.id,
        company_id=contact.company_id,
        opportunity_id=order.opportunity_id,
        body=order.checkout_url and f"Link do checkout: {order.checkout_url}",
        meta={"sales_order": str(order.id), "provider": provider, **(order.tracking or {})},
    )
    contact.last_activity_at = now
    await db.flush()

    event = {
        "paid": "sale.paid",
        "refunded": "sale.refunded",
        "abandoned": "sale.abandoned",
    }.get(order.status)
    if event:
        await emit_event(
            db,
            event,
            {
                "order_id": order.id,
                "provider": provider,
                "external_id": order.external_id,
                "reference": order.reference,
                "status": order.status,
                "product": order.product,
                "amount": str(order.amount) if order.amount is not None else None,
                "currency": order.currency,
                "checkout_url": order.checkout_url,
                "opportunity_id": order.opportunity_id,
                "contact": await contact_data(db, contact),
                "tracking": order.tracking,
            },
        )
    return order, True


async def receive(
    db: AsyncSession, provider: str, data: OrderData, raw: dict[str, Any]
) -> SalesOrder:
    """Processa e faz commit. Dois webhooks simultâneos do mesmo pedido: o segundo refaz."""
    try:
        order, _ = await process(db, provider, data, raw)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        order, _ = await process(db, provider, data, raw)
        await db.commit()
    return order
