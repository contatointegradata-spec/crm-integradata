import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.core.validators import Name

WebhookEvent = Literal[
    "lead.captured",
    "lead.qualified",
    "contact.created",
    "opportunity.created",
    "opportunity.stage_changed",
    "marketing.client_lead",
    "sale.paid",  # venda aprovada (Kiwify/Shopify)
    "sale.refunded",
    "sale.abandoned",  # carrinho abandonado (Kiwify)
    "prospect.due",  # 1ª mensagem de prospecção por nicho
]


class WebhookIn(BaseModel):
    name: Name = Field(max_length=100)
    url: HttpUrl
    events: list[WebhookEvent] = Field(min_length=1)
    is_active: bool = True


class WebhookUpdate(BaseModel):
    name: Name | None = Field(default=None, max_length=100)
    url: HttpUrl | None = None
    events: list[WebhookEvent] | None = Field(default=None, min_length=1)
    is_active: bool | None = None
    rotate_secret: bool = False


class WebhookOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    url: str
    secret: str
    events: list[str]
    is_active: bool
    last_delivery_at: datetime | None
    last_status: str | None
    created_at: datetime


class DeliveryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    endpoint_id: uuid.UUID
    event: str
    payload: dict[str, Any]
    status: str
    attempts: int
    next_attempt_at: datetime | None
    last_attempt_at: datetime | None
    response_status: int | None
    last_error: str | None
    created_at: datetime
