import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.validators import Name

Trigger = Literal[
    "lead.captured",
    "contact.created",
    "opportunity.created",
    "opportunity.stage_changed",
    "task.overdue",
    "contract.expiring",
    "company.tagged",
]
Op = Literal["equals", "not_equals", "contains", "not_contains", "is_empty", "not_empty"]
ActionType = Literal[
    "create_task", "add_tag", "move_stage", "assign_owner", "call_webhook", "prospect_whatsapp"
]


class Condition(BaseModel):
    field: str = Field(min_length=1, max_length=80, pattern=r"^[a-z_]+(\.[a-z_]+)*$")
    op: Op
    value: str | None = Field(default=None, max_length=200)


class Action(BaseModel):
    type: ActionType
    params: dict[str, Any] = Field(default_factory=dict)


class AutomationFields(BaseModel):
    conditions: list[Condition] | None = Field(default=None, max_length=10)
    actions: list[Action] | None = Field(default=None, min_length=1, max_length=10)
    is_active: bool | None = None


class AutomationIn(AutomationFields):
    name: Name = Field(max_length=100)
    trigger: Trigger
    actions: list[Action] = Field(min_length=1, max_length=10)


class AutomationUpdate(AutomationFields):
    name: Name | None = Field(default=None, max_length=100)
    trigger: Trigger | None = None


class AutomationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    trigger: str
    conditions: list[Condition]
    actions: list[Action]
    is_active: bool
    runs_count: int
    last_run_at: datetime | None
    last_status: str | None
    created_at: datetime


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    automation_id: uuid.UUID
    event: str
    status: str
    detail: str | None
    created_at: datetime
    finished_at: datetime | None


class TriggerInfo(BaseModel):
    key: str
    label: str
    fields: list[dict[str, str]]
