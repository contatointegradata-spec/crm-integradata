"""Busca global (paleta Ctrl+K e campo de busca): contatos, empresas e tarefas de uma vez."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from app.core.db import get_db
from app.core.text import fold, format_phone
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact
from app.modules.contracts.models import Contract
from app.modules.opportunities.models import Opportunity
from app.modules.tasks.models import Task

router = APIRouter(prefix="/search", tags=["search"])


class SearchHit(BaseModel):
    id: uuid.UUID
    type: str  # contact | company | task
    title: str
    subtitle: str | None = None


class SearchOut(BaseModel):
    contacts: list[SearchHit]
    companies: list[SearchHit]
    opportunities: list[SearchHit]
    contracts: list[SearchHit]
    tasks: list[SearchHit]


def _match(stmt: Select[Any], column: Any, q: str, is_pg: bool) -> Select[Any]:
    """Todas as palavras contidas; no Postgres também aceita erros de digitação (trigram)."""
    tokens = fold(q).split()
    exact = and_(*[column.like(f"%{t}%") for t in tokens])
    if is_pg and len(fold(q)) >= 3:
        fuzzy = func.word_similarity(fold(q), column) > 0.45
        return stmt.where(or_(exact, fuzzy)).order_by(func.word_similarity(fold(q), column).desc())
    return stmt.where(exact)


@router.get("", response_model=SearchOut, summary="Busca global")
async def search(
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=6, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> SearchOut:
    is_pg = db.get_bind().dialect.name == "postgresql"

    contacts_stmt = (
        _match(select(Contact).where(Contact.deleted_at.is_(None)), Contact.search_text, q, is_pg)
        .order_by(Contact.name)
        .limit(limit)
    )
    contacts = []
    for c in (await db.execute(contacts_stmt)).scalars():
        detail = c.company.name if c.company else (c.emails[0].email if c.emails else None)
        if not detail and c.phones:
            detail = format_phone(c.phones[0].phone)
        contacts.append(SearchHit(id=c.id, type="contact", title=c.name, subtitle=detail))

    companies_stmt = (
        _match(select(Company).where(Company.deleted_at.is_(None)), Company.search_text, q, is_pg)
        .order_by(Company.name)
        .limit(limit)
    )
    companies = [
        SearchHit(
            id=c.id,
            type="company",
            title=c.name,
            subtitle=" · ".join(p for p in [c.segment, c.city] if p) or None,
        )
        for c in (await db.execute(companies_stmt)).scalars()
    ]

    opp_stmt = (
        _match(
            select(Opportunity).where(Opportunity.deleted_at.is_(None)),
            Opportunity.search_text,
            q,
            is_pg,
        )
        .order_by(Opportunity.created_at.desc())
        .limit(limit)
    )
    opportunities = [
        SearchHit(
            id=o.id,
            type="opportunity",
            title=o.title,
            subtitle=" · ".join(
                p for p in [o.stage.name, o.company.name if o.company else None] if p
            ),
        )
        for o in (await db.execute(opp_stmt)).scalars()
    ]

    contract_stmt = (
        _match(
            select(Contract).where(Contract.deleted_at.is_(None)), Contract.search_text, q, is_pg
        )
        .order_by(Contract.created_at.desc())
        .limit(limit)
    )
    contracts = [
        SearchHit(id=c.id, type="contract", title=f"{c.number} — {c.title}", subtitle=None)
        for c in (await db.execute(contract_stmt)).scalars()
    ]

    task_stmt = select(Task).where(Task.deleted_at.is_(None), Task.status == "open")
    for token in q.split():
        task_stmt = task_stmt.where(func.lower(Task.title).like(f"%{token.lower()}%"))
    tasks = [
        SearchHit(
            id=t.id,
            type="task",
            title=t.title,
            subtitle=t.due_date.strftime("%d/%m") if t.due_date else None,
        )
        for t in (await db.execute(task_stmt.order_by(Task.due_date).limit(limit))).scalars()
    ]
    return SearchOut(
        contacts=contacts,
        companies=companies,
        opportunities=opportunities,
        contracts=contracts,
        tasks=tasks,
    )
