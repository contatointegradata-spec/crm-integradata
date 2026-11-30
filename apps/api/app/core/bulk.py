import uuid
from typing import Literal

from pydantic import BaseModel, Field

BulkAction = Literal["delete", "restore", "add_tags", "remove_tags", "set_owner", "set_status"]


class BulkIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)
    action: BulkAction
    tag_ids: list[uuid.UUID] = Field(default_factory=list)
    owner_id: uuid.UUID | None = None
    status: str | None = None


class BulkOut(BaseModel):
    affected: int
