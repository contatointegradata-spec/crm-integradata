import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Provider = Literal["kiwify", "shopify"]


class ChannelIn(BaseModel):
    is_active: bool = True
    # Em branco: mantém o segredo já salvo.
    secret: str | None = Field(default=None, max_length=300)
    shop_domain: str | None = Field(default=None, max_length=200)
    send_capi: bool = True
    pipeline_id: uuid.UUID | None = None


class ChannelOut(BaseModel):
    provider: Provider
    configured: bool
    is_active: bool
    secret_hint: str | None
    shop_domain: str | None
    send_capi: bool
    pipeline_id: uuid.UUID | None
    last_event_at: datetime | None
    webhook_url: str


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    external_id: str
    reference: str | None
    status: str
    last_event: str | None
    customer_name: str | None
    email: str | None
    phone: str | None
    product: str | None
    amount: Decimal | None
    currency: str
    payment_method: str | None
    checkout_url: str | None
    contact_id: uuid.UUID | None
    opportunity_id: uuid.UUID | None
    occurred_at: datetime
    tracking: dict[str, Any]


class OrderPage(BaseModel):
    items: list[OrderOut]
    next_cursor: str | None


class SummaryOut(BaseModel):
    paid_count: int
    paid_total: Decimal
    refunded_count: int
    abandoned_count: int
    pending_count: int
