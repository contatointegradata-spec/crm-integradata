"""Vendas: configuração das plataformas, lista de pedidos e webhooks públicos."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError
from app.core.pagination import build_page, paginate
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_session_admin
from app.modules.auth.models import User
from app.modules.sales import service
from app.modules.sales.models import PROVIDERS, SalesChannel, SalesOrder
from app.modules.sales.schemas import (
    ChannelIn,
    ChannelOut,
    OrderOut,
    OrderPage,
    Provider,
    SummaryOut,
)

router = APIRouter(prefix="/sales", tags=["sales"])


def _channel_out(provider: str, channel: SalesChannel | None) -> ChannelOut:
    return ChannelOut(
        provider=provider,
        configured=bool(channel and channel.secret_enc),
        is_active=channel.is_active if channel else False,
        secret_hint=channel.secret_hint if channel else None,
        shop_domain=channel.shop_domain if channel else None,
        send_capi=channel.send_capi if channel else True,
        pipeline_id=channel.pipeline_id if channel else None,
        last_event_at=channel.last_event_at if channel else None,
        webhook_url=service.webhook_url(provider),
    )


@router.get("/channels", response_model=list[ChannelOut], summary="Kiwify e Shopify")
async def channels(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[ChannelOut]:
    return [_channel_out(p, await service.get_channel(db, p)) for p in PROVIDERS]


@router.put("/channels/{provider}", response_model=ChannelOut, summary="Configurar plataforma")
async def save_channel(
    provider: Provider,
    data: ChannelIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> ChannelOut:
    existing = await service.get_channel(db, provider)
    if not data.secret and not (existing and existing.secret_enc):
        raise AppError(422, "secret_required", "Cole o token/segredo do webhook da plataforma.")
    channel = await service.save_channel(db, provider, data.model_dump())
    await record_audit(
        db,
        action="sales.channel_saved",
        actor=user,
        entity_type="sales_channel",
        entity_id=channel.id,
        changes={"provider": provider, "secret_changed": bool(data.secret)},
    )
    await db.commit()
    return _channel_out(provider, channel)


@router.get("/orders", response_model=OrderPage, summary="Pedidos recebidos")
async def orders(
    provider: Provider | None = None,
    status: str | None = None,
    cursor: str | None = None,
    limit: int = Query(50, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> OrderPage:
    stmt = select(SalesOrder)
    if provider:
        stmt = stmt.where(SalesOrder.provider == provider)
    if status:
        stmt = stmt.where(SalesOrder.status == status)
    stmt = paginate(
        stmt,
        sort_col=SalesOrder.occurred_at,
        id_col=SalesOrder.id,
        descending=True,
        cursor=cursor,
        limit=limit,
    )
    rows = list((await db.execute(stmt)).scalars())
    items, next_cursor = build_page(rows, limit=limit, sort_attr="occurred_at")
    return OrderPage(items=[OrderOut.model_validate(o) for o in items], next_cursor=next_cursor)


@router.get("/summary", response_model=SummaryOut, summary="Resumo dos últimos N dias")
async def summary(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> SummaryOut:
    since = datetime.now(UTC) - timedelta(days=days)
    rows = (
        await db.execute(
            select(SalesOrder.status, func.count(), func.coalesce(func.sum(SalesOrder.amount), 0))
            .where(SalesOrder.occurred_at >= since)
            .group_by(SalesOrder.status)
        )
    ).all()
    by = {status: (int(count), Decimal(str(total))) for status, count, total in rows}
    return SummaryOut(
        paid_count=by.get("paid", (0, 0))[0],
        paid_total=by.get("paid", (0, Decimal(0)))[1],
        refunded_count=by.get("refunded", (0, 0))[0],
        abandoned_count=by.get("abandoned", (0, 0))[0],
        pending_count=by.get("pending", (0, 0))[0],
    )


# --- Webhooks públicos (sem login; autenticados pela assinatura) ------------------------------


async def _body(request: Request) -> tuple[bytes, dict[str, Any]]:
    raw = await request.body()
    if len(raw) > 1_000_000:
        raise AppError(413, "payload_too_large", "Corpo grande demais.")
    try:
        payload = json.loads(raw or b"{}")
    except ValueError as exc:
        raise AppError(422, "invalid_json", "JSON inválido.") from exc
    if not isinstance(payload, dict):
        raise AppError(422, "invalid_json", "Esperava um objeto JSON.")
    return raw, payload


@router.post("/webhook/kiwify", summary="Webhook da Kiwify (assinado por `signature`)")
async def kiwify_webhook(
    request: Request, signature: str | None = None, db: AsyncSession = Depends(get_db)
) -> dict[str, Any]:
    raw, payload = await _body(request)
    secret = service.secret_of(await service.get_channel(db, "kiwify"))
    if secret is None:
        raise AppError(404, "not_configured", "Kiwify não configurada no CRM.")
    if not service.verify_kiwify(secret, raw, signature):
        raise AppError(401, "invalid_signature", "Assinatura da Kiwify inválida.")
    order = await service.receive(db, "kiwify", service.parse_kiwify(payload), payload)
    return {"ok": True, "order_id": str(order.id), "status": order.status}


@router.post("/webhook/shopify", summary="Webhook da Shopify (header X-Shopify-Hmac-Sha256)")
async def shopify_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    raw, payload = await _body(request)
    channel = await service.get_channel(db, "shopify")
    secret = service.secret_of(channel)
    if secret is None or channel is None:
        raise AppError(404, "not_configured", "Shopify não configurada no CRM.")
    if not service.verify_shopify(secret, raw, request.headers.get("x-shopify-hmac-sha256")):
        raise AppError(401, "invalid_signature", "Assinatura da Shopify inválida.")
    shop = (request.headers.get("x-shopify-shop-domain") or "").lower()
    if channel.shop_domain and shop and shop != channel.shop_domain:
        raise AppError(403, "wrong_shop", "Webhook de outra loja.")
    topic = request.headers.get("x-shopify-topic") or ""
    if topic not in ("orders/create", "orders/paid", "orders/cancelled", "refunds/create"):
        return {"ok": True, "ignored": topic}  # responde 200 para a Shopify não insistir
    order = await service.receive(db, "shopify", service.parse_shopify(topic, payload), payload)
    return {"ok": True, "order_id": str(order.id), "status": order.status}
