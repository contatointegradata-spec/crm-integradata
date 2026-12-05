import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


class InboundIn(BaseModel):
    phone: str = Field(min_length=8, max_length=30)
    text: str = Field(default="", max_length=10000)
    name: str | None = Field(default=None, max_length=200)  # pushName do WhatsApp


class OutboundIn(BaseModel):
    phone: str = Field(min_length=8, max_length=30)
    text: str = Field(min_length=1, max_length=10000)
    kind: Literal["ai", "followup", "human", "prospecting"] = "ai"


class QualifyIn(BaseModel):
    phone: str = Field(min_length=8, max_length=30)
    name: str = Field(default="", max_length=200)
    interest: str = Field(min_length=1, max_length=100)  # serviço de interesse
    notes: str | None = Field(default=None, max_length=5000)


class LeadSummary(BaseModel):
    """Contexto do lead devolvido ao agente do n8n."""

    contact_id: uuid.UUID
    name: str
    status: str
    is_new: bool
    phone: str | None
    opportunity_id: uuid.UUID | None
    stage: str | None
    interest: str | None
    opt_out: bool
    url: str
    # {name, tag, pains, offer, tone, instructions, company, test_mode} ou null
    niche: dict[str, Any] | None = None
