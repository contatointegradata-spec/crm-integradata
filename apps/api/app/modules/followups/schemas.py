import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.validators import Name

Trigger = Literal["lead.qualified", "stage_entered", "remarketing_lost", "remarketing_silent"]


class Step(BaseModel):
    delay_hours: float = Field(ge=0, le=24 * 90)
    objective: str = Field(min_length=3, max_length=1000)


class CadenceIn(BaseModel):
    name: Name = Field(max_length=100)
    trigger: Trigger
    trigger_stage_id: uuid.UUID | None = None
    remarketing_days: int | None = Field(default=None, ge=1, le=365)
    steps: list[Step] = Field(min_length=1, max_length=10)
    business_hours: bool = True
    start_hour: int = Field(default=8, ge=0, le=23)
    end_hour: int = Field(default=18, ge=1, le=24)
    weekdays: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    is_active: bool = True

    @model_validator(mode="after")
    def _check(self) -> "CadenceIn":
        if self.start_hour >= self.end_hour:
            raise ValueError("O horário de início precisa ser antes do fim.")
        if any(d < 0 or d > 6 for d in self.weekdays) or not self.weekdays:
            raise ValueError("Dias da semana inválidos.")
        return self


class CadenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    trigger: str
    trigger_stage_id: uuid.UUID | None
    remarketing_days: int | None
    steps: list[Step]
    business_hours: bool
    start_hour: int
    end_hour: int
    weekdays: list[int]
    is_active: bool
    active_runs: int = 0


class RunOut(BaseModel):
    id: uuid.UUID
    cadence_id: uuid.UUID
    cadence_name: str
    contact_id: uuid.UUID
    contact_name: str
    opportunity_id: uuid.UUID | None
    step: int  # próximo passo (1-based)
    total_steps: int
    next_at: datetime | None
    status: str
    stop_reason: str | None
    last_sent_at: datetime | None
    created_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    step_index: int
    objective: str | None
    text: str | None
    status: str
    error: str | None
    created_at: datetime


class StartIn(BaseModel):
    cadence_id: uuid.UUID
    contact_id: uuid.UUID
    opportunity_id: uuid.UUID | None = None


class SentIn(BaseModel):
    text: str = Field(min_length=1, max_length=10000)


class FailedIn(BaseModel):
    error: str = Field(min_length=1, max_length=2000)


class StatsOut(BaseModel):
    active: int
    waiting: int
    sent_today: int
    daily_limit: int
