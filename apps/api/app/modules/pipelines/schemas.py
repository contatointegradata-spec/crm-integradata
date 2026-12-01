import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.validators import Name

StageKind = Literal["open", "won", "lost"]
Tone = Literal["neutral", "brand", "success", "warning", "danger", "info"]


class StageIn(BaseModel):
    name: Name
    color: Tone = "neutral"
    probability: int = Field(default=0, ge=0, le=100)
    kind: StageKind = "open"


class StageUpdate(BaseModel):
    name: Name | None = None
    color: Tone | None = None
    probability: int | None = Field(default=None, ge=0, le=100)
    kind: StageKind | None = None


class StageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    color: str
    probability: int
    kind: str
    position: int


class PipelineIn(BaseModel):
    name: Name
    # Sem etapas: cria um conjunto padrão (Novo, Em andamento, Ganho, Perdido)
    stages: list[StageIn] | None = Field(default=None, max_length=20)


class PipelineUpdate(BaseModel):
    name: Name | None = None
    is_archived: bool | None = None
    position: int | None = None


class PipelineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    position: int
    is_archived: bool
    stages: list[StageOut]


class StageOrderIn(BaseModel):
    stage_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)
