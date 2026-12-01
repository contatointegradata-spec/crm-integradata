import uuid
from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.crud import UserRef
from app.core.validators import Name, OptStr
from app.modules.companies.schemas import CompanyRef
from app.modules.contacts.schemas import ContactRef

TaskKind = Literal["todo", "call", "meeting", "follow_up", "email", "whatsapp"]
TaskPriority = Literal["low", "normal", "high"]
TaskStatus = Literal["open", "done", "canceled"]
Recurrence = Literal["none", "daily", "weekly", "monthly", "yearly"]
# Atalhos de filtro por prazo (no fuso do negócio)
DueFilter = Literal["overdue", "today", "today_or_overdue", "upcoming", "no_date", "week"]


class TaskFields(BaseModel):
    description: OptStr = Field(default=None, max_length=10000)
    kind: TaskKind | None = None
    priority: TaskPriority | None = None
    due_date: date | None = None
    due_time: time | None = None
    recurrence: Recurrence | None = None
    assignee_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    opportunity_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None


class TaskIn(TaskFields):
    title: Name


class TaskUpdate(TaskFields):
    title: Name | None = None
    status: TaskStatus | None = None


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    description: str | None
    kind: str
    priority: str
    status: str
    due_date: date | None
    due_time: time | None
    recurrence: str
    completed_at: datetime | None
    assignee: UserRef | None
    contact: ContactRef | None
    company: CompanyRef | None
    opportunity_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    created_at: datetime
    updated_at: datetime
    # Calculado no fuso do negócio
    is_overdue: bool = False


class TaskCompleteOut(BaseModel):
    task: TaskOut
    # Próxima ocorrência criada (tarefas recorrentes)
    next_task: TaskOut | None = None
