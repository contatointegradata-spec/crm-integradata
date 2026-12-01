import calendar
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import Select, case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import now_local, today_local
from app.core.crud import apply_changes
from app.core.errors import AppError
from app.modules.activities.service import _touch_contact, log_system_event
from app.modules.auth.models import User
from app.modules.companies.service import get_company
from app.modules.contacts.service import get_contact
from app.modules.tasks.models import Task
from app.modules.tasks.schemas import TaskIn, TaskOut, TaskUpdate

KIND_LABELS = {
    "todo": "Tarefa",
    "call": "Ligação",
    "meeting": "Reunião",
    "follow_up": "Follow-up",
    "email": "E-mail",
    "whatsapp": "WhatsApp",
}


def is_overdue(task: Task) -> bool:
    if task.status != "open" or task.due_date is None:
        return False
    now = now_local()
    if task.due_date < now.date():
        return True
    return bool(task.due_date == now.date() and task.due_time and task.due_time < now.time())


def to_out(task: Task) -> TaskOut:
    out = TaskOut.model_validate(task)
    out.is_overdue = is_overdue(task)
    return out


def next_due(current: date, recurrence: str) -> date:
    if recurrence == "daily":
        return current + timedelta(days=1)
    if recurrence == "weekly":
        return current + timedelta(weeks=1)
    if recurrence == "monthly":
        month = current.month % 12 + 1
        year = current.year + (current.month == 12)
        day = min(current.day, calendar.monthrange(year, month)[1])  # 31/01 -> 28/02
        return date(year, month, day)
    if recurrence == "yearly":
        try:
            return current.replace(year=current.year + 1)
        except ValueError:  # 29/02
            return current.replace(year=current.year + 1, day=28)
    raise ValueError(recurrence)


@dataclass
class TaskFilters:
    status: str | None = "open"
    due: str | None = None
    assignee_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    opportunity_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    kind: str | None = None


def filtered_query(f: TaskFilters) -> Select[Any]:
    stmt = select(Task).where(Task.deleted_at.is_(None))
    if f.status:
        stmt = stmt.where(Task.status == f.status)
    today = today_local()
    if f.due == "overdue":
        stmt = stmt.where(Task.due_date < today)
    elif f.due == "today":
        stmt = stmt.where(Task.due_date == today)
    elif f.due == "today_or_overdue":
        stmt = stmt.where(Task.due_date <= today)
    elif f.due == "upcoming":
        stmt = stmt.where(Task.due_date > today)
    elif f.due == "week":
        stmt = stmt.where(Task.due_date >= today, Task.due_date <= today + timedelta(days=7))
    elif f.due == "no_date":
        stmt = stmt.where(Task.due_date.is_(None))
    for attr in (
        "assignee_id",
        "contact_id",
        "company_id",
        "opportunity_id",
        "contract_id",
        "kind",
    ):
        value = getattr(f, attr)
        if value:
            stmt = stmt.where(getattr(Task, attr) == value)
    return stmt


async def list_tasks(db: AsyncSession, f: TaskFilters, limit: int) -> list[Task]:
    stmt = filtered_query(f)
    if f.status == "open":
        # Abertas: por prazo (sem prazo no fim), depois prioridade.
        priority = case({"high": 0, "normal": 1, "low": 2}, value=Task.priority, else_=1)
        stmt = stmt.order_by(
            Task.due_date.is_(None), Task.due_date, Task.due_time.is_(None), Task.due_time, priority
        )
    else:
        stmt = stmt.order_by(Task.completed_at.desc().nulls_last(), Task.updated_at.desc())
    stmt = stmt.limit(limit)
    return list((await db.execute(stmt)).scalars())


async def get_task(db: AsyncSession, task_id: uuid.UUID) -> Task:
    task = await db.get(Task, task_id)
    if not task or task.deleted_at is not None:
        raise AppError(404, "not_found", "Tarefa não encontrada.")
    return task


async def _check_links(db: AsyncSession, values: dict[str, Any]) -> None:
    if values.get("opportunity_id"):
        from app.modules.opportunities.service import get_opportunity

        opp = await get_opportunity(db, values["opportunity_id"])
        if not values.get("contact_id"):
            values["contact_id"] = opp.contact_id
        if not values.get("company_id"):
            values["company_id"] = opp.company_id
    if values.get("contract_id"):
        from app.modules.contracts.service import get_contract

        contract = await get_contract(db, values["contract_id"])
        if not values.get("contact_id"):
            values["contact_id"] = contract.contact_id
        if not values.get("company_id"):
            values["company_id"] = contract.company_id
    if values.get("contact_id"):
        contact = await get_contact(db, values["contact_id"])
        # Tarefa do contato também aparece na empresa dele.
        if not values.get("company_id") and contact.company_id:
            values["company_id"] = contact.company_id
    if values.get("company_id"):
        await get_company(db, values["company_id"])
    if values.get("assignee_id") and not await db.get(User, values["assignee_id"]):
        raise AppError(422, "invalid_assignee", "Responsável não encontrado.")


async def create_task(db: AsyncSession, data: TaskIn, actor: User) -> Task:
    values = {k: v for k, v in data.model_dump().items() if v is not None}
    values.setdefault("assignee_id", actor.id)
    await _check_links(db, values)
    if values.get("recurrence", "none") != "none" and not values.get("due_date"):
        raise AppError(422, "due_date_required", "Tarefas recorrentes precisam de um prazo.")
    task = Task(**values)
    db.add(task)
    await db.flush()
    await db.refresh(task, ["assignee", "contact", "company"])
    return task


async def update_task(
    db: AsyncSession, task: Task, data: TaskUpdate, actor: User
) -> tuple[dict[str, Any], Task | None]:
    values = data.model_dump(exclude_unset=True)
    for required in ("title", "kind", "priority", "recurrence", "status"):
        if required in values and values[required] is None:
            values.pop(required)
    status = values.pop("status", None)
    await _check_links(db, values)
    changes = apply_changes(task, values)
    next_task = None
    if status and status != task.status:
        if status == "done":
            next_task = await complete_task(db, task, actor)
        else:
            task.status = status
            task.completed_at = None
        changes["status"] = {"para": status}
    await db.flush()
    await db.refresh(task, ["assignee", "contact", "company"])
    return changes, next_task


async def complete_task(db: AsyncSession, task: Task, actor: User) -> Task | None:
    """Conclui, registra na timeline e, se for recorrente, cria a próxima ocorrência."""
    if task.status == "done":
        return None
    now = datetime.now(UTC)
    task.status = "done"
    task.completed_at = now
    if task.contact_id or task.company_id:
        await log_system_event(
            db,
            f"{KIND_LABELS.get(task.kind, 'Tarefa')} concluída: {task.title}",
            kind="task",
            task_id=task.id,
            contact_id=task.contact_id,
            company_id=task.company_id,
            opportunity_id=task.opportunity_id,
            contract_id=task.contract_id,
            actor=actor,
        )
        if task.kind in ("call", "meeting", "follow_up", "email", "whatsapp"):
            await _touch_contact(db, task.contact_id, now)

    next_task = None
    if task.recurrence != "none" and task.due_date:
        # Próxima data a partir do prazo (não de hoje), pulando datas que já passaram.
        due = next_due(task.due_date, task.recurrence)
        today = today_local()
        while due < today:
            due = next_due(due, task.recurrence)
        next_task = Task(
            title=task.title,
            description=task.description,
            kind=task.kind,
            priority=task.priority,
            due_date=due,
            due_time=task.due_time,
            recurrence=task.recurrence,
            assignee_id=task.assignee_id,
            contact_id=task.contact_id,
            company_id=task.company_id,
            opportunity_id=task.opportunity_id,
            contract_id=task.contract_id,
        )
        db.add(next_task)
        await db.flush()
        await db.refresh(next_task, ["assignee", "contact", "company"])
    return next_task


async def reopen_task(db: AsyncSession, task: Task) -> None:
    task.status = "open"
    task.completed_at = None
    await db.flush()
