"""Log de auditoria (somente leitura, só para admin)."""

import uuid
from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_tz
from app.core.db import get_db
from app.core.pagination import Page, build_page, paginate
from app.modules.audit.models import AuditLog
from app.modules.audit.schemas import AuditActor, AuditOut
from app.modules.auth.deps import require_session_admin
from app.modules.auth.models import User

router = APIRouter(prefix="/audit", tags=["audit"])


def _day_start(d: date) -> datetime:
    # Em UTC: ver a nota em dashboard/reports.py (_start).
    return datetime.combine(d, time.min, tzinfo=business_tz()).astimezone(UTC)


@router.get("", response_model=Page[AuditOut], summary="Listar eventos de auditoria")
async def list_audit(
    action: str | None = Query(None, max_length=100, description="Prefixo, ex.: 'contact.'"),
    entity_type: str | None = Query(None, max_length=50),
    entity_id: uuid.UUID | None = None,
    actor_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    cursor: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_session_admin),
) -> Page[AuditOut]:
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if actor_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_id)
    if date_from:
        stmt = stmt.where(AuditLog.created_at >= _day_start(date_from))
    if date_to:
        stmt = stmt.where(AuditLog.created_at < _day_start(date_to + timedelta(days=1)))
    stmt = paginate(
        stmt,
        sort_col=AuditLog.created_at,
        id_col=AuditLog.id,
        descending=True,
        cursor=cursor,
        limit=limit,
    )
    rows, next_cursor = build_page(
        list((await db.execute(stmt)).scalars()), limit=limit, sort_attr="created_at"
    )
    # Nomes de quem fez, numa consulta só (evita N+1).
    ids = {r.actor_user_id for r in rows if r.actor_user_id}
    names = (
        dict((await db.execute(select(User.id, User.name).where(User.id.in_(ids)))).tuples().all())
        if ids
        else {}
    )
    items = []
    for r in rows:
        out = AuditOut.model_validate(r)
        if r.actor_user_id in names:
            out.actor = AuditActor(id=r.actor_user_id, name=names[r.actor_user_id])
        items.append(out)
    return Page[AuditOut](items=items, next_cursor=next_cursor)
