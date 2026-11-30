import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TagColor = Literal["neutral", "brand", "success", "warning", "danger", "info"]


class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color: TagColor = "neutral"


class TagUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=60)
    color: TagColor | None = None


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    color: str


class TagWithUsage(TagOut):
    contacts_count: int = 0
    companies_count: int = 0
