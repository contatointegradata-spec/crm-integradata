import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class AuditActor(BaseModel):
    id: uuid.UUID
    name: str


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    action: str
    entity_type: str | None
    entity_id: uuid.UUID | None
    changes: dict[str, Any] | None
    ip: str | None
    created_at: datetime
    actor: AuditActor | None = None
