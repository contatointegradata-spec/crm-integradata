"""Vendas que chegam da Kiwify e da Shopify (webhooks).

Cada venda vira (ou atualiza) um contato e uma oportunidade ganha no CRM. Assim o funil, os
relatórios e a Conversions API da Meta enxergam a receita real das campanhas.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin
from app.modules.opportunities.models import Money

PROVIDERS = ("kiwify", "shopify")
# paid: aprovada · pending: aguardando pagamento (Pix/boleto) · refunded: reembolsada ou
# chargeback · abandoned: carrinho abandonado · canceled: recusada/cancelada.
ORDER_STATUSES = ("paid", "pending", "refunded", "abandoned", "canceled")


class SalesChannel(UUIDPkMixin, TimestampMixin, Base):
    """Configuração de uma plataforma de vendas (uma linha por plataforma)."""

    __tablename__ = "sales_channels"

    provider: Mapped[str] = mapped_column(String(20), unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Kiwify: token do webhook · Shopify: chave de assinatura dos webhooks. Criptografado (Fernet).
    secret_enc: Mapped[str | None] = mapped_column(Text)
    secret_hint: Mapped[str | None] = mapped_column(String(8))
    shop_domain: Mapped[str | None] = mapped_column(String(200))  # loja.myshopify.com
    # Mandar a compra para a Meta (CAPI). Desligue se o pixel da plataforma já envia Purchase.
    send_capi: Mapped[bool] = mapped_column(Boolean, default=True)
    pipeline_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("pipelines.id", ondelete="SET NULL")
    )
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SalesOrder(UUIDPkMixin, TimestampMixin, Base):
    """Um pedido/venda, atualizado a cada webhook do mesmo pedido."""

    __tablename__ = "sales_orders"
    __table_args__ = (UniqueConstraint("provider", "external_id"),)

    provider: Mapped[str] = mapped_column(String(20), index=True)
    external_id: Mapped[str] = mapped_column(String(100))
    reference: Mapped[str | None] = mapped_column(String(100))  # ex.: "#1001" na Shopify
    status: Mapped[str] = mapped_column(String(20), index=True)
    last_event: Mapped[str | None] = mapped_column(String(60))
    customer_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(30))
    product: Mapped[str | None] = mapped_column(String(300))
    amount: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), default="BRL")
    payment_method: Mapped[str | None] = mapped_column(String(40))
    checkout_url: Mapped[str | None] = mapped_column(Text)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("opportunities.id", ondelete="SET NULL")
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    tracking: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
