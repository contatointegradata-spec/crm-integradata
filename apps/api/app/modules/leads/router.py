import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.leads import service
from app.modules.leads.models import LeadResult
from app.modules.leads.schemas import (
    ImportIn,
    ImportOut,
    ResultOut,
    ResultUpdate,
    SearchDetail,
    SearchIn,
    SearchOut,
    StatusOut,
)

router = APIRouter(prefix="/leads", tags=["leads"])


async def _detail(db: AsyncSession, search_id: uuid.UUID) -> SearchDetail:
    found = await service.get_search(db, search_id)
    return SearchDetail(
        **SearchOut.model_validate(found).model_dump(),
        results=[ResultOut.model_validate(r) for r in await service.results_of(db, search_id)],
    )


@router.get("/status", response_model=StatusOut, summary="Chaves configuradas e gasto do mês")
async def status(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> StatusOut:
    s = get_settings()
    return StatusOut(
        ai_configured=bool(s.anthropic_api_key),
        places_configured=bool(s.google_places_api_key),
        month_cost_usd=await service.month_cost(db),
        monthly_budget_usd=s.leads_monthly_budget_usd,
        model=s.leads_model,
    )


@router.post("/search", response_model=SearchDetail, status_code=201, summary="Buscar leads")
async def search(
    data: SearchIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> SearchDetail:
    found = await service.search(db, data.prompt, user, qualify=data.qualify)
    await record_audit(
        db,
        action="leads.search",
        actor=user,
        entity_type="lead_search",
        entity_id=found.id,
        changes={"prompt": data.prompt, "results": found.results_count},
    )
    await db.commit()
    return await _detail(db, found.id)


@router.get("/searches", response_model=list[SearchOut], summary="Histórico de buscas")
async def searches(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[SearchOut]:
    return [SearchOut.model_validate(s) for s in await service.list_searches(db)]


@router.get("/searches/{search_id}", response_model=SearchDetail, summary="Resultados")
async def search_detail(
    search_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> SearchDetail:
    return await _detail(db, search_id)


@router.patch("/results/{result_id}", response_model=ResultOut, summary="Descartar/reativar")
async def update_result(
    result_id: uuid.UUID,
    data: ResultUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ResultOut:
    r = await db.get(LeadResult, result_id)
    if r is None:
        raise AppError(404, "not_found", "Resultado não encontrado.")
    if r.status == "imported":
        raise AppError(409, "already_imported", "Este lead já foi importado.")
    r.status = data.status
    await db.commit()
    return ResultOut.model_validate(r)


@router.post("/import", response_model=ImportOut, summary="Importar selecionados")
async def import_results(
    data: ImportIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> ImportOut:
    imported, skipped, contacts = await service.import_results(
        db, data.result_ids, create_opportunity=data.create_opportunity, user=user
    )
    await record_audit(
        db,
        action="leads.import",
        actor=user,
        changes={"imported": imported, "skipped": skipped},
    )
    await db.commit()
    return ImportOut(imported=imported, skipped=skipped, contact_ids=contacts)
