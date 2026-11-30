"""Timeline unificada: tudo o que aconteceu com um contato ou empresa."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.pagination import build_page, paginate
from app.modules.activities.models import Activity
from app.modules.activities.schemas import ActivityIn
from app.modules.auth.models import User


async def _touch_contact(db: AsyncSession, contact_id: uuid.UUID | None, when: datetime) -> None:
    """Atualiza `last_activity_at` do contato (usado em "sem contato há X dias")."""
    from app.modules.contacts.models import Contact  # import tardio: evita ciclo

    if not contact_id:
        return
    await db.execute(
        update(Contact)
        .where(
            Contact.id == contact_id,
            or_(Contact.last_activity_at.is_(None), Contact.last_activity_at < when),
        )
        .values(last_activity_at=when)
        .execution_options(synchronize_session=False)
    )


async def log_system_event(
    db: AsyncSession,
    subject: str,
    *,
    contact_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    actor: User | None = None,
    kind: str = "system",
    task_id: uuid.UUID | None = None,
    meta: dict[str, Any] | None = None,
    body: str | None = None,
) -> Activity:
    activity = Activity(
        kind=kind,
        subject=subject,
        body=body,
        occurred_at=datetime.now(UTC),
        contact_id=contact_id,
        company_id=company_id,
        task_id=task_id,
        author_id=actor.id if actor else None,
        meta=meta,
    )
    db.add(activity)
    await db.flush()
    return activity


async def create_activity(db: AsyncSession, data: ActivityIn, actor: User) -> Activity:
    from app.modules.companies.service import get_company
    from app.modules.contacts.service import get_contact

    company_id = data.company_id
    if data.contact_id:
        contact = await get_contact(db, data.contact_id)
        # Nota no contato também aparece na empresa dele.
        company_id = company_id or contact.company_id
    if data.company_id:
        await get_company(db, data.company_id)
    when = data.occurred_at or datetime.now(UTC)
    activity = Activity(
        kind=data.kind,
        subject=data.subject,
        body=data.body,
        occurred_at=when,
        contact_id=data.contact_id,
        company_id=company_id,
        author_id=actor.id,
    )
    db.add(activity)
    await db.flush()
    if data.kind != "note":
        await _touch_contact(db, data.contact_id, when)
    return activity


async def get_activity(db: AsyncSession, activity_id: uuid.UUID) -> Activity:
    activity = await db.get(Activity, activity_id)
    if not activity or activity.deleted_at is not None:
        raise AppError(404, "not_found", "Registro da timeline não encontrado.")
    return activity


async def timeline(
    db: AsyncSession,
    *,
    contact_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    cursor: str | None,
    limit: int,
) -> tuple[list[Activity], str | None]:
    """Mais recentes primeiro. Na empresa, inclui o que aconteceu com os contatos dela."""
    from app.modules.contacts.models import Contact

    stmt = select(Activity).where(Activity.deleted_at.is_(None))
    if contact_id:
        stmt = stmt.where(Activity.contact_id == contact_id)
    elif company_id:
        company_contacts = select(Contact.id).where(Contact.company_id == company_id)
        stmt = stmt.where(
            or_(Activity.company_id == company_id, Activity.contact_id.in_(company_contacts))
        )
    stmt = paginate(
        stmt,
        sort_col=Activity.occurred_at,
        id_col=Activity.id,
        descending=True,
        cursor=cursor,
        limit=limit,
    )
    rows = list((await db.execute(stmt)).scalars())
    return build_page(rows, limit=limit, sort_attr="occurred_at")
