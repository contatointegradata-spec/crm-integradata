import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.crud import UserRef
from app.core.validators import Name

Scope = Literal["read", "write"]


class ApiKeyIn(BaseModel):
    name: Name = Field(max_length=100)
    scopes: list[Scope] = Field(default=["read", "write"], min_length=1)


class ApiKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    prefix: str
    scopes: list[str]
    created_by: UserRef | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class ApiKeyCreated(ApiKeyOut):
    # A chave completa aparece só nesta resposta.
    key: str
