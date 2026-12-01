"""Regras do pipeline: criar, mover entre etapas (ganha/perdida), histórico e forecast."""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.crud import apply_changes
from app.core.errors import AppError
from app.core.money import brl, q
from app.core.text import fold
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.companies.service import apply_text_search, get_company
from app.modules.contacts.service import get_contact
from app.modules.custom_fields.service import validate_values
from app.modules.opportunities.models import Opportunity, OpportunityStageHistory
from app.modules.opportunities.schemas import MoveIn, OpportunityIn, OpportunityUpdate
from app.modules.pipelines.models import Pipeline, Stage
from app.modules.pipelines.service import ensure_defaults, get_stage

SORTS: dict[str, Any] = {
    "created_at": Opportunity.created_at,
    "value": Opportunity.value,
    "expected_close_date": Opportunity.expected_close_date,
    "title": Opportunity.title,
}


def build_search_text(o: Opportunity) -> str:
    parts = [o.title, o.source, *(o.products or [])]
    if o.contact:
        parts.append(o.contact.name)
    if o.company:
        parts.append(o.company.name)
    return fold(" ".join(p for p in parts if p))


def weighted(value: Decimal | None, probability: int) -> Decimal:
    return q((value or 0) * Decimal(probability) / 100)


@dataclass
class OppFilters:
    pipeline_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None
    status: str | None = None
    owner_id: uuid.UUID | None = None
    contact_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    q: str | None = None


def filtered_query(f: OppFilters) -> Select[Any]:
    stmt = select(Opportunity).where(Opportunity.deleted_at.is_(None))
    stmt = apply_text_search(stmt, Opportunity.search_text, f.q)
    for attr in ("pipeline_id", "stage_id", "status", "owner_id", "contact_id", "company_id"):
        value = getattr(f, attr)
        if value:
            stmt = stmt.where(getattr(Opportunity, attr) == value)
    return stmt


async def list_opportunities(
    db: AsyncSession, f: OppFilters, *, sort: str, limit: int
) -> list[Opportunity]:
    stmt = filtered_query(f)
    if sort == "position":
        # Ordem do kanban: posição da etapa, depois posição do card
        stmt = stmt.join(Stage, Stage.id == Opportunity.stage_id).order_by(
            Stage.position, Opportunity.position, Opportunity.created_at
        )
    else:
        col = SORTS[sort.lstrip("-")]
        order = col.desc().nulls_last() if sort.startswith("-") else col.asc().nulls_last()
        stmt = stmt.order_by(order, Opportunity.id)
    return list((await db.execute(stmt.limit(limit))).scalars())


async def contracts_count(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    from app.modules.contracts.models import Contract

    if not ids:
        return {}
    stmt = (
        select(Contract.opportunity_id, func.count())
        .where(Contract.opportunity_id.in_(ids), Contract.deleted_at.is_(None))
        .group_by(Contract.opportunity_id)
    )
    return {oid: int(n) for oid, n in (await db.execute(stmt)).all()}


async def get_opportunity(db: AsyncSession, opp_id: uuid.UUID) -> Opportunity:
    opp = await db.get(Opportunity, opp_id)
    if not opp or opp.deleted_at is not None:
        raise AppError(404, "not_found", "Oportunidade não encontrada.")
    return opp


async def _resolve_stage(
    db: AsyncSession, pipeline_id: uuid.UUID | None, stage_id: uuid.UUID | None
) -> Stage:
    if stage_id:
        stage = await get_stage(db, stage_id)
        if pipeline_id and stage.pipeline_id != pipeline_id:
            raise AppError(422, "invalid_stage", "A etapa não pertence a este pipeline.")
        return stage
    await ensure_defaults(db)
    if pipeline_id:
        pipeline = await db.get(Pipeline, pipeline_id)
        if not pipeline:
            raise AppError(422, "invalid_pipeline", "Pipeline não encontrado.")
    else:
        pipeline = (
            await db.execute(
                select(Pipeline)
                .where(Pipeline.is_archived.is_(False))
                .order_by(Pipeline.position, Pipeline.created_at)
                .limit(1)
            )
        ).scalar_one()
    first_open = next((s for s in pipeline.stages if s.kind == "open"), None)
    if not first_open:
        raise AppError(422, "open_stage_required", "O pipeline não tem etapa aberta.")
    return first_open


async def _check_links(db: AsyncSession, values: dict[str, Any]) -> None:
    if values.get("contact_id"):
        contact = await get_contact(db, values["contact_id"])
        if not values.get("company_id") and contact.company_id:
            values["company_id"] = contact.company_id  # herda a empresa do contato
    if values.get("company_id"):
        await get_company(db, values["company_id"])
    if values.get("owner_id") and not await db.get(User, values["owner_id"]):
        raise AppError(422, "invalid_owner", "Responsável não encontrado.")


async def _end_position(db: AsyncSession, stage_id: uuid.UUID) -> float:
    current = await db.scalar(
        select(func.max(Opportunity.position)).where(
            Opportunity.stage_id == stage_id, Opportunity.deleted_at.is_(None)
        )
    )
    return float(current or 0) + 1024


async def create_opportunity(db: AsyncSession, data: OpportunityIn, actor: User) -> Opportunity:
    stage = await _resolve_stage(db, data.pipeline_id, data.stage_id)
    values = data.model_dump(
        exclude={"pipeline_id", "stage_id", "custom_fields"}, exclude_none=True
    )
    values.setdefault("owner_id", actor.id)
    await _check_links(db, values)
    now = datetime.now(UTC)
    opp = Opportunity(
        **values,
        pipeline_id=stage.pipeline_id,
        stage_id=stage.id,
        status=stage.kind,
        stage_entered_at=now,
        closed_at=now if stage.kind != "open" else None,
        position=await _end_position(db, stage.id),
    )
    opp.products = [p.strip() for p in (data.products or []) if p.strip()]
    opp.custom_fields = await validate_values(db, "opportunity", data.custom_fields)
    db.add(opp)
    await db.flush()
    await db.refresh(opp, ["stage", "pipeline", "contact", "company", "owner"])
    opp.search_text = build_search_text(opp)
    db.add(
        OpportunityStageHistory(
            opportunity_id=opp.id, to_stage_id=stage.id, actor_id=actor.id, changed_at=now
        )
    )
    await log_system_event(
        db,
        f"Oportunidade criada: {opp.title}",
        contact_id=opp.contact_id,
        company_id=opp.company_id,
        opportunity_id=opp.id,
        actor=actor,
    )
    from app.modules.webhooks.service import emit_event, opportunity_data

    await emit_event(db, "opportunity.created", await opportunity_data(db, opp))
    return opp


async def update_opportunity(
    db: AsyncSession, opp: Opportunity, data: OpportunityUpdate, actor: User
) -> tuple[dict[str, Any], bool]:
    values = data.model_dump(
        exclude_unset=True, exclude={"stage_id", "custom_fields", "lost_reason"}
    )
    if values.get("title") is None:
        values.pop("title", None)
    if "products" in values:
        values["products"] = [p.strip() for p in (values["products"] or []) if p.strip()]
    await _check_links(db, values)
    changes = apply_changes(opp, values)
    if data.custom_fields is not None:
        cf = await validate_values(db, "opportunity", data.custom_fields, current=opp.custom_fields)
        changes.update(apply_changes(opp, {"custom_fields": cf}))
    won = False
    if data.stage_id and data.stage_id != opp.stage_id:
        won = await move_opportunity(
            db, opp, MoveIn(stage_id=data.stage_id, lost_reason=data.lost_reason), actor
        )
        changes["stage_id"] = {"para": str(data.stage_id)}
    elif "lost_reason" in data.model_fields_set and opp.status == "lost":
        if not data.lost_reason:
            raise AppError(422, "lost_reason_required", "Informe o motivo da perda.")
        changes.update(apply_changes(opp, {"lost_reason": data.lost_reason}))
    await db.flush()
    await db.refresh(opp, ["stage", "pipeline", "contact", "company", "owner"])
    opp.search_text = build_search_text(opp)
    return changes, won


async def move_opportunity(db: AsyncSession, opp: Opportunity, data: MoveIn, actor: User) -> bool:
    """Move para outra etapa/posição. Devolve True quando a oportunidade acabou de ser ganha."""
    stage = await get_stage(db, data.stage_id)
    if stage.pipeline_id != opp.pipeline_id:
        raise AppError(422, "invalid_stage", "A etapa não pertence ao pipeline da oportunidade.")
    if stage.kind == "lost" and not (data.lost_reason or opp.lost_reason):
        raise AppError(422, "lost_reason_required", "Informe o motivo da perda.")

    # Nova posição: antes do card `before_id`, ou no fim da coluna.
    if data.before_id and data.before_id != opp.id:
        before = await get_opportunity(db, data.before_id)
        prev = await db.scalar(
            select(func.max(Opportunity.position)).where(
                Opportunity.stage_id == stage.id,
                Opportunity.position < before.position,
                Opportunity.deleted_at.is_(None),
                Opportunity.id != opp.id,
            )
        )
        lower = float(prev) if prev is not None else before.position - 1024
        opp.position = (lower + before.position) / 2
    elif data.before_id is None:
        opp.position = await _end_position(db, stage.id)

    if stage.id == opp.stage_id:
        await db.flush()
        return False  # só reordenou dentro da coluna

    now = datetime.now(UTC)
    previous = opp.stage
    entered = opp.stage_entered_at
    if entered and entered.tzinfo is None:  # SQLite (testes) devolve sem fuso; é UTC
        entered = entered.replace(tzinfo=UTC)
    seconds = int((now - entered).total_seconds()) if entered else None
    db.add(
        OpportunityStageHistory(
            opportunity_id=opp.id,
            from_stage_id=previous.id,
            to_stage_id=stage.id,
            actor_id=actor.id,
            seconds_in_previous=seconds,
            changed_at=now,
        )
    )
    was_open = opp.status == "open"
    opp.stage_id = stage.id
    opp.stage = stage
    opp.status = stage.kind
    opp.stage_entered_at = now
    if stage.kind == "open":
        opp.closed_at = None
        opp.lost_reason = None
    else:
        opp.closed_at = opp.closed_at if not was_open and opp.closed_at else now
    if stage.kind == "lost":
        opp.lost_reason = data.lost_reason or opp.lost_reason
    else:
        opp.lost_reason = None

    if stage.kind == "won":
        amount = " + ".join(
            p
            for p in [
                brl(opp.value) if opp.value else "",
                f"{brl(opp.mrr)}/mês" if opp.mrr else "",
            ]
            if p
        )
        subject = f"Oportunidade ganha: {opp.title}" + (f" ({amount})" if amount else "")
    elif stage.kind == "lost":
        subject = f"Oportunidade perdida: {opp.title} — {opp.lost_reason}"
    else:
        subject = f"{opp.title}: {previous.name} → {stage.name}"
    await log_system_event(
        db,
        subject,
        contact_id=opp.contact_id,
        company_id=opp.company_id,
        opportunity_id=opp.id,
        actor=actor,
        meta={"from": str(previous.id), "to": str(stage.id), "kind": stage.kind},
    )
    await db.flush()
    from app.modules.webhooks.service import emit_event, opportunity_data

    await emit_event(
        db, "opportunity.stage_changed", await opportunity_data(db, opp, previous_stage=previous)
    )
    return stage.kind == "won" and previous.kind != "won"


async def forecast(db: AsyncSession, pipeline_id: uuid.UUID | None) -> dict[str, Any]:
    stmt = filtered_query(OppFilters(pipeline_id=pipeline_id))
    opps = list((await db.execute(stmt)).scalars())
    today = today_local()
    month_start = today.replace(day=1)

    by_month: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "count": 0,
            "value": Decimal(0),
            "weighted_value": Decimal(0),
            "mrr": Decimal(0),
            "weighted_mrr": Decimal(0),
        }
    )
    by_stage: dict[uuid.UUID, dict[str, Any]] = {}
    totals: dict[str, Any] = {
        "open_count": 0,
        "open_value": Decimal(0),
        "weighted_value": Decimal(0),
        "open_mrr": Decimal(0),
        "weighted_mrr": Decimal(0),
        "won_this_month_value": Decimal(0),
        "won_this_month_mrr": Decimal(0),
        "no_date_count": 0,
    }
    for o in opps:
        if o.status == "won" and o.closed_at and o.closed_at.date() >= month_start:
            totals["won_this_month_value"] += o.value or 0
            totals["won_this_month_mrr"] += o.mrr or 0
        if o.status != "open":
            continue
        p = o.stage.probability
        totals["open_count"] += 1
        totals["open_value"] += o.value or 0
        totals["open_mrr"] += o.mrr or 0
        totals["weighted_value"] += weighted(o.value, p)
        totals["weighted_mrr"] += weighted(o.mrr, p)
        st = by_stage.setdefault(
            o.stage_id,
            {
                "stage_id": o.stage_id,
                "name": o.stage.name,
                "color": o.stage.color,
                "probability": p,
                "position": o.stage.position,
                "count": 0,
                "value": Decimal(0),
                "weighted_value": Decimal(0),
                "mrr": Decimal(0),
            },
        )
        st["count"] += 1
        st["value"] += o.value or 0
        st["weighted_value"] += weighted(o.value, p)
        st["mrr"] += o.mrr or 0
        if not o.expected_close_date:
            totals["no_date_count"] += 1
            continue
        # Previsão atrasada (data no passado) conta no mês atual.
        key = max(o.expected_close_date, month_start).strftime("%Y-%m")
        m = by_month[key]
        m["count"] += 1
        m["value"] += o.value or 0
        m["weighted_value"] += weighted(o.value, p)
        m["mrr"] += o.mrr or 0
        m["weighted_mrr"] += weighted(o.mrr, p)
    return {
        **{k: (q(v) if isinstance(v, Decimal) else v) for k, v in totals.items()},
        "by_month": [{"month": k, **v} for k, v in sorted(by_month.items())],
        "by_stage": sorted(by_stage.values(), key=lambda s: s["position"]),
    }
