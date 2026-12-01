import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.crud import UserRef
from app.core.validators import Name
from app.modules.contacts.schemas import ContactStatus

Slug = str  # validado no service (letras minúsculas, números e hífen)
CaptureStatus = Literal["created", "updated", "error"]


class SourceFields(BaseModel):
    contact_status: ContactStatus | None = None
    tag_names: list[str] | None = Field(default=None, max_length=20)
    owner_id: uuid.UUID | None = None
    create_opportunity: bool | None = None
    pipeline_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    create_task: bool | None = None
    task_due_days: int | None = Field(default=None, ge=0, le=30)
    is_active: bool | None = None


class SourceIn(SourceFields):
    name: Name = Field(max_length=100)
    slug: Slug = Field(min_length=2, max_length=50)


class SourceUpdate(SourceFields):
    name: Name | None = Field(default=None, max_length=100)


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    token_hint: str
    is_active: bool
    contact_status: str
    tag_names: list[str]
    owner: UserRef | None
    create_opportunity: bool
    pipeline_id: uuid.UUID | None
    stage_id: uuid.UUID | None
    create_task: bool
    task_due_days: int
    last_captured_at: datetime | None
    created_at: datetime
    webhook_url: str = ""


class SourceWithToken(SourceOut):
    # O token completo só aparece na criação e ao gerar um novo.
    token: str


class RefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID | None
    source_slug: str
    idempotency_key: str | None
    status: str
    payload: dict[str, Any]
    tracking: dict[str, Any] | None
    contact_id: uuid.UUID | None
    opportunity_id: uuid.UUID | None
    task_id: uuid.UUID | None
    error: str | None
    created_at: datetime
    updated_at: datetime
    contact: RefOut | None = None


class CaptureResult(BaseModel):
    """Resposta do webhook público."""

    ok: bool
    event_id: uuid.UUID
    status: str
    replayed: bool = False
    contact_id: uuid.UUID | None = None
    opportunity_id: uuid.UUID | None = None
    task_id: uuid.UUID | None = None
