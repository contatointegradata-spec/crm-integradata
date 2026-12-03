"""Relatórios comerciais: origem dos leads, funil, tempo por etapa e desempenho por responsável.

Tudo é calculado em Python sobre consultas agregadas simples: o volume de um CRM de uso
interno é pequeno, e assim o mesmo código roda no Postgres e no SQLite dos testes.
"""

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_tz, today_local
from app.core.db import get_db
from app.core.errors import AppError
from app.core.money import q
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.contacts.models import Contact
from app.modules.opportunities.models import Opportunity, OpportunityStageHistory
from app.modules.pipelines.models import Pipeline, Stage

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class SourceRow(BaseModel):
    source: str
    leads: int
    opportunities: int
    won: int
    won_value: Decimal


class StageRow(BaseModel):
    stage_id: uuid.UUID
    name: str
    kind: str
    reached: int  # oportunidades criadas no período que passaram por esta etapa
    conversion: float | None  # % em relação à etapa anterior (aberta)
    open_now: int
    open_value: Decimal
    avg_days: float | None  # tempo médio que ficaram nesta etapa antes de sair


class OwnerRow(BaseModel):
    owner_id: uuid.UUID | None
    name: str
    open: int
    open_value: Decimal
    won: int
    won_value: Decimal
    lost: int
    win_rate: float | None


class ReportsOut(BaseModel):
    date_from: date
    date_to: date
    pipeline_id: uuid.UUID | None
    pipeline_name: str | None
    new_leads: int
    new_opportunities: int
    won: int
    won_value: Decimal
    lost: int
    win_rate: float | None
    by_source: list[SourceRow]
    funnel: list[StageRow]
    by_owner: list[OwnerRow]


def _start(d: date) -> datetime:
    # Meia-noite em Brasília, convertida para UTC: o SQLite (testes) ignora o fuso ao comparar,
    # então sem a conversão os leads criados entre 21h e 24h caíam fora do período.
    return datetime.combine(d, time.min, tzinfo=business_tz()).astimezone(UTC)


def _rate(part: int, total: int) -> float | None:
    return round(part * 100 / total, 1) if total else None


def _value(opp: Opportunity) -> Decimal:
    return (opp.value or Decimal(0)) + (opp.mrr or Decimal(0)) * 12


@router.get("/reports", response_model=ReportsOut, summary="Relatórios comerciais")
async def reports(
    date_from: date | None = None,
    date_to: date | None = None,
    pipeline_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ReportsOut:
    today = today_local()
    date_to = date_to or today
    date_from = date_from or date_to - timedelta(days=29)
    if date_from > date_to:
        raise AppError(400, "invalid_period", "A data inicial é depois da final.")
    start, end = _start(date_from), _start(date_to + timedelta(days=1))

    pipeline = (
        await db.get(Pipeline, pipeline_id)
        if pipeline_id
        else await db.scalar(
            select(Pipeline)
            .where(Pipeline.is_archived.is_(False))
            .order_by(Pipeline.position, Pipeline.name)
            .limit(1)
        )
    )
    if pipeline_id and pipeline is None:
        raise AppError(404, "not_found", "Pipeline não encontrado.")

    # --- Leads (contatos novos) por origem ---
    leads_by_source: dict[str, int] = defaultdict(int)
    for source, n in (
        await db.execute(
            select(Contact.source, func.count())
            .where(
                Contact.deleted_at.is_(None), Contact.created_at >= start, Contact.created_at < end
            )
            .group_by(Contact.source)
        )
    ).tuples():
        leads_by_source[source or "Sem origem"] += int(n)

    # --- Oportunidades do período (criadas) e fechadas no período ---
    alive = (Opportunity.deleted_at.is_(None),)
    created = list(
        (
            await db.execute(
                select(Opportunity).where(
                    *alive, Opportunity.created_at >= start, Opportunity.created_at < end
                )
            )
        ).scalars()
    )
    closed = list(
        (
            await db.execute(
                select(Opportunity).where(
                    *alive,
                    Opportunity.status.in_(("won", "lost")),
                    Opportunity.closed_at >= start,
                    Opportunity.closed_at < end,
                )
            )
        ).scalars()
    )
    won = [o for o in closed if o.status == "won"]
    lost = [o for o in closed if o.status == "lost"]

    sources: dict[str, SourceRow] = {}

    def row(name: str) -> SourceRow:
        if name not in sources:
            sources[name] = SourceRow(
                source=name, leads=0, opportunities=0, won=0, won_value=Decimal(0)
            )
        return sources[name]

    for name, n in leads_by_source.items():
        row(name).leads = n
    for o in created:
        row(o.source or "Sem origem").opportunities += 1
    for o in won:
        src = row(o.source or "Sem origem")
        src.won += 1
        src.won_value = q(src.won_value + _value(o))

    # --- Funil e tempo por etapa (pipeline escolhido) ---
    funnel: list[StageRow] = []
    if pipeline is not None:
        stages = list(
            (
                await db.execute(
                    select(Stage).where(Stage.pipeline_id == pipeline.id).order_by(Stage.position)
                )
            ).scalars()
        )
        created_ids = [o.id for o in created if o.pipeline_id == pipeline.id]
        reached: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
        if created_ids:
            for opp_id, to_stage in (
                await db.execute(
                    select(
                        OpportunityStageHistory.opportunity_id,
                        OpportunityStageHistory.to_stage_id,
                    ).where(OpportunityStageHistory.opportunity_id.in_(created_ids))
                )
            ).tuples():
                if to_stage:
                    reached[to_stage].add(opp_id)
        # Funil cumulativo: quem chegou a uma etapa aberta mais adiante (ou foi ganho)
        # também passou pelas anteriores, mesmo que tenha pulado alguma no kanban.
        cumulative: set[uuid.UUID] = set()
        for s in stages:
            if s.kind == "won":
                cumulative |= reached[s.id]
        for s in reversed([s for s in stages if s.kind == "open"]):
            cumulative |= reached[s.id]
            reached[s.id] = set(cumulative)

        durations: dict[uuid.UUID, list[int]] = defaultdict(list)
        for from_stage, seconds in (
            await db.execute(
                select(
                    OpportunityStageHistory.from_stage_id,
                    OpportunityStageHistory.seconds_in_previous,
                ).where(
                    OpportunityStageHistory.changed_at >= start,
                    OpportunityStageHistory.changed_at < end,
                    OpportunityStageHistory.seconds_in_previous.is_not(None),
                )
            )
        ).tuples():
            if from_stage and seconds is not None:
                durations[from_stage].append(int(seconds))

        open_now: dict[uuid.UUID, list[Opportunity]] = defaultdict(list)
        for o in (
            await db.execute(
                select(Opportunity).where(
                    *alive, Opportunity.pipeline_id == pipeline.id, Opportunity.status == "open"
                )
            )
        ).scalars():
            open_now[o.stage_id].append(o)

        previous: int | None = None
        for s in stages:
            n = len(reached[s.id])
            d = durations.get(s.id)
            funnel.append(
                StageRow(
                    stage_id=s.id,
                    name=s.name,
                    kind=s.kind,
                    reached=n,
                    conversion=_rate(n, previous) if previous is not None else None,
                    open_now=len(open_now[s.id]),
                    open_value=q(sum((_value(o) for o in open_now[s.id]), Decimal(0))),
                    avg_days=round(sum(d) / len(d) / 86400, 1) if d else None,
                )
            )
            if s.kind == "open":
                previous = n

    # --- Por responsável ---
    owners: dict[uuid.UUID | None, OwnerRow] = {}
    names = dict((await db.execute(select(User.id, User.name))).tuples().all())

    def owner(owner_id: uuid.UUID | None) -> OwnerRow:
        if owner_id not in owners:
            owners[owner_id] = OwnerRow(
                owner_id=owner_id,
                name=names.get(owner_id, "Sem responsável") if owner_id else "Sem responsável",
                open=0,
                open_value=Decimal(0),
                won=0,
                won_value=Decimal(0),
                lost=0,
                win_rate=None,
            )
        return owners[owner_id]

    for o in (
        await db.execute(select(Opportunity).where(*alive, Opportunity.status == "open"))
    ).scalars():
        r = owner(o.owner_id)
        r.open += 1
        r.open_value = q(r.open_value + _value(o))
    for o in won:
        r = owner(o.owner_id)
        r.won += 1
        r.won_value = q(r.won_value + _value(o))
    for o in lost:
        owner(o.owner_id).lost += 1
    for r in owners.values():
        r.win_rate = _rate(r.won, r.won + r.lost)

    return ReportsOut(
        date_from=date_from,
        date_to=date_to,
        pipeline_id=pipeline.id if pipeline else None,
        pipeline_name=pipeline.name if pipeline else None,
        new_leads=sum(leads_by_source.values()),
        new_opportunities=len(created),
        won=len(won),
        won_value=q(sum((_value(o) for o in won), Decimal(0))),
        lost=len(lost),
        win_rate=_rate(len(won), len(won) + len(lost)),
        by_source=sorted(sources.values(), key=lambda r: (-r.leads, -r.opportunities, r.source)),
        funnel=funnel,
        by_owner=sorted(owners.values(), key=lambda r: (-r.won_value, -r.open_value, r.name)),
    )
