import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.csv_export import csv_response
from app.core.db import get_db
from app.core.errors import AppError
from app.core.pagination import Page
from app.modules.activities.schemas import ActivityOut
from app.modules.activities.service import timeline
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.opportunities import service
from app.modules.opportunities.models import Opportunity
from app.modules.opportunities.schemas import (
    ForecastOut,
    MoveIn,
    MoveOut,
    OpportunityIn,
    OpportunityOut,
    OpportunityUpdate,
    OppSort,
    OppStatus,
)

router = APIRouter(prefix="/opportunities", tags=["opportunities"])


def filters_dep(
    pipeline_id: uuid.UUID | None = None,
    stage_id: uuid.UUID | None = None,
    status: OppStatus | None = None,
    owner_id: uuid.UUID | None = None,
    contact_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    q: str | None = Query(default=None, max_length=200),
) -> service.OppFilters:
    return service.OppFilters(
        pipeline_id=pipeline_id,
        stage_id=stage_id,
        status=status,
        owner_id=owner_id,
        contact_id=contact_id,
        company_id=company_id,
        q=q,
    )


async def _out(db: AsyncSession, opps: list[Opportunity]) -> list[OpportunityOut]:
    counts = await service.contracts_count(db, [o.id for o in opps])
    result = []
    for o in opps:
        out = OpportunityOut.model_validate(o)
        out.contracts_count = counts.get(o.id, 0)
        result.append(out)
    return result


@router.get("", response_model=list[OpportunityOut], summary="Listar oportunidades")
async def list_opportunities(
    filters: service.OppFilters = Depends(filters_dep),
    sort: OppSort = "position",
    limit: int = Query(default=500, ge=1, le=2000),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[OpportunityOut]:
    # Sem cursor de propósito: o kanban precisa do pipeline inteiro de uma vez (ADR-024).
    return await _out(db, await service.list_opportunities(db, filters, sort=sort, limit=limit))


@router.get("/forecast", response_model=ForecastOut, summary="Previsão (forecast ponderado)")
async def forecast(
    pipeline_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ForecastOut:
    return ForecastOut.model_validate(await service.forecast(db, pipeline_id))


@router.get("/export.csv", summary="Exportar oportunidades (CSV)")
async def export_opportunities(
    filters: service.OppFilters = Depends(filters_dep),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    opps = await service.list_opportunities(db, filters, sort="position", limit=10000)
    status_label = {"open": "Aberta", "won": "Ganha", "lost": "Perdida"}
    header = [
        "id",
        "titulo",
        "pipeline",
        "etapa",
        "situacao",
        "valor",
        "mrr",
        "probabilidade",
        "previsao_fechamento",
        "contato",
        "empresa",
        "responsavel",
        "origem",
        "produtos",
        "motivo_perda",
        "criada_em",
        "fechada_em",
    ]
    rows = [
        [
            o.id,
            o.title,
            o.pipeline.name,
            o.stage.name,
            status_label[o.status],
            float(o.value) if o.value is not None else None,
            float(o.mrr) if o.mrr is not None else None,
            o.stage.probability,
            o.expected_close_date,
            o.contact.name if o.contact else None,
            o.company.name if o.company else None,
            o.owner.name if o.owner else None,
            o.source,
            o.products,
            o.lost_reason,
            o.created_at,
            o.closed_at,
        ]
        for o in opps
    ]
    await record_audit(db, action="opportunity.exported", actor=user, changes={"rows": len(rows)})
    await db.commit()
    return csv_response("oportunidades.csv", header, rows)


@router.post("", response_model=OpportunityOut, status_code=201, summary="Criar oportunidade")
async def create_opportunity(
    data: OpportunityIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> OpportunityOut:
    opp = await service.create_opportunity(db, data, user)
    await record_audit(
        db, action="opportunity.created", actor=user, entity_type="opportunity", entity_id=opp.id
    )
    await db.commit()
    return (await _out(db, [opp]))[0]


@router.get("/{opp_id}", response_model=OpportunityOut, summary="Detalhe")
async def get_opportunity(
    opp_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> OpportunityOut:
    return (await _out(db, [await service.get_opportunity(db, opp_id)]))[0]


@router.patch("/{opp_id}", response_model=MoveOut, summary="Editar (inclusive trocar etapa)")
async def update_opportunity(
    opp_id: uuid.UUID,
    data: OpportunityUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MoveOut:
    opp = await service.get_opportunity(db, opp_id)
    changes, won = await service.update_opportunity(db, opp, data, user)
    if changes:
        await record_audit(
            db,
            action="opportunity.updated",
            actor=user,
            entity_type="opportunity",
            entity_id=opp.id,
            changes=changes,
        )
    await db.commit()
    return MoveOut(opportunity=(await _out(db, [opp]))[0], suggest_contract=won)


@router.post("/{opp_id}/move", response_model=MoveOut, summary="Mover no kanban")
async def move_opportunity(
    opp_id: uuid.UUID,
    data: MoveIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MoveOut:
    opp = await service.get_opportunity(db, opp_id)
    from_stage = opp.stage_id
    won = await service.move_opportunity(db, opp, data, user)
    if from_stage != opp.stage_id:
        await record_audit(
            db,
            action="opportunity.stage_changed",
            actor=user,
            entity_type="opportunity",
            entity_id=opp.id,
            changes={"stage_id": {"de": str(from_stage), "para": str(opp.stage_id)}},
        )
    await db.commit()
    await db.refresh(opp, ["stage"])
    return MoveOut(opportunity=(await _out(db, [opp]))[0], suggest_contract=won)


@router.delete("/{opp_id}", status_code=204, summary="Excluir (lixeira)")
async def delete_opportunity(
    opp_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> Response:
    opp = await service.get_opportunity(db, opp_id)
    opp.deleted_at = datetime.now(UTC)
    await record_audit(
        db, action="opportunity.deleted", actor=user, entity_type="opportunity", entity_id=opp.id
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{opp_id}/restore", response_model=OpportunityOut, summary="Desfazer exclusão")
async def restore_opportunity(
    opp_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> OpportunityOut:
    opp = await db.get(Opportunity, opp_id)
    if not opp:
        raise AppError(404, "not_found", "Oportunidade não encontrada.")
    opp.deleted_at = None
    await record_audit(
        db, action="opportunity.restored", actor=user, entity_type="opportunity", entity_id=opp.id
    )
    await db.commit()
    return (await _out(db, [opp]))[0]


@router.get("/{opp_id}/timeline", response_model=Page[ActivityOut], summary="Timeline")
async def opportunity_timeline(
    opp_id: uuid.UUID,
    cursor: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Page[ActivityOut]:
    await service.get_opportunity(db, opp_id)
    items, next_cursor = await timeline(db, opportunity_id=opp_id, cursor=cursor, limit=limit)
    return Page(items=[ActivityOut.model_validate(a) for a in items], next_cursor=next_cursor)
