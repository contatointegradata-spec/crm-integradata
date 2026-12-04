import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin

# Eventos que o CRM envia. "ping" é só o "Enviar teste" da tela.
WEBHOOK_EVENTS = (
    "lead.captured",
    "lead.qualified",
    "contact.created",
    "opportunity.created",
    "opportunity.stage_changed",
    "followup.due",  # o CRM pede ao n8n que escreva e envie um follow-up (fluxo 07)
    "marketing.client_lead",  # lead do Lead Ads de um cliente de tráfego (repassar a ele)
    "sale.paid",  # venda aprovada (Kiwify/Shopify)
    "sale.refunded",
    "sale.abandoned",  # carrinho abandonado (Kiwify)
)
DELIVERY_STATUSES = ("pending", "success", "failed")


class WebhookEndpoint(UUIDPkMixin, TimestampMixin, Base):
    """Destino dos eventos (em geral um Webhook do n8n)."""

    __tablename__ = "webhook_endpoints"

    name: Mapped[str] = mapped_column(String(100))
    url: Mapped[str] = mapped_column(String(500))
    # Segredo do HMAC. Fica legível para o admin conseguir configurar o destino (ADR-032).
    secret: Mapped[str] = mapped_column(String(100))
    events: Mapped[list[str]] = mapped_column(JSONType, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str | None] = mapped_column(String(20))


class WebhookDelivery(UUIDPkMixin, TimestampMixin, Base):
    """Uma tentativa de entrega (com retentativas) de um evento para um destino."""

    __tablename__ = "webhook_deliveries"

    endpoint_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), index=True
    )
    event: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    response_status: Mapped[int | None] = mapped_column(Integer)
    last_error: Mapped[str | None] = mapped_column(Text)
