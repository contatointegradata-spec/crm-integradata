"""Tela "Hoje": números do dia e agenda (tarefas de hoje e atrasadas)."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.db import get_db
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.contacts.models import Contact
from app.modules.contacts.schemas import ContactOut
from app.modules.tasks import service as tasks
from app.modules.tasks.models import Task
from app.modules.tasks.schemas import TaskOut

router = APIRouter(prefix="/today", tags=["today"])


class TodayOut(BaseModel):
    date: str
    tasks_today: int
    tasks_overdue: int
    follow_ups_pending: int
    new_leads_7d: int
    agenda: list[TaskOut]
    recent_contacts: list[ContactOut]


@router.get("", response_model=TodayOut, summary="Resumo do dia")
async def today(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> TodayOut:
    day = today_local()
    open_tasks = (
        select(func.count())
        .select_from(Task)
        .where(Task.deleted_at.is_(None), Task.status == "open")
    )
    tasks_today = await db.scalar(open_tasks.where(Task.due_date == day)) or 0
    overdue = await db.scalar(open_tasks.where(Task.due_date < day)) or 0
    follow_ups = (
        await db.scalar(open_tasks.where(Task.kind == "follow_up", Task.due_date <= day)) or 0
    )
    since = datetime.now(UTC) - timedelta(days=7)
    new_leads = (
        await db.scalar(
            select(func.count())
            .select_from(Contact)
            .where(Contact.deleted_at.is_(None), Contact.created_at >= since)
        )
        or 0
    )

    agenda = await tasks.list_tasks(
        db, tasks.TaskFilters(status="open", due="today_or_overdue"), 50
    )
    recent = (
        await db.execute(
            select(Contact)
            .where(Contact.deleted_at.is_(None))
            .order_by(Contact.created_at.desc())
            .limit(5)
        )
    ).scalars()
    return TodayOut(
        date=day.isoformat(),
        tasks_today=tasks_today,
        tasks_overdue=overdue,
        follow_ups_pending=follow_ups,
        new_leads_7d=new_leads,
        agenda=[tasks.to_out(t) for t in agenda],
        recent_contacts=[ContactOut.model_validate(c) for c in recent],
    )
