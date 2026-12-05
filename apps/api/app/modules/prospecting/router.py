"""Prospecção por nicho: nichos (roteiros), fila, configurações e confirmações do n8n."""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.pagination import build_page, paginate
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_admin
from app.modules.auth.models import User
from app.modules.companies.models import Company
from app.modules.prospecting import service
from app.modules.prospecting.models import ITEM_STATUSES, Niche, ProspectItem
from app.modules.prospecting.schemas import (
    EnqueueIn,
    EnqueueOut,
    ItemOut,
    ItemPage,
    NicheIn,
    NicheOut,
    NicheUpdate,
    ReasonIn,
    SentIn,
    SettingsIn,
    SettingsOut,
)
from app.modules.tags.models import Tag

router = APIRouter(prefix="/prospecting", tags=["prospecting"])


async def _niche_out(
    db: AsyncSession, niche: Niche, counts: dict[str, int] | None = None
) -> NicheOut:
    tag = await db.get(Tag, niche.tag_id)
    return NicheOut(
        id=niche.id,
        tag_id=niche.tag_id,
        tag_name=tag.name if tag else "",
        name=niche.name,
        pains=niche.pains,
        offer=niche.offer,
        tone=niche.tone,
        instructions=niche.instructions,
        is_active=niche.is_active,
        automation_id=niche.automation_id,
        counts=counts or {},
        created_at=niche.created_at,
    )


async def _settings_out(db: AsyncSession) -> SettingsOut:
    row = await service.get_settings_row(db)
    out = SettingsOut.model_validate(row)
    out.has_endpoint = await service.has_endpoint(db)
    out.sent_today = await service.sent_today(db)
    out.queued = await service.queued_count(db)
    return out


def _to_out(r: ProspectItem, company: Company | None, niche: Niche | None) -> ItemOut:
    return ItemOut(
        id=r.id,
        company_id=r.company_id,
        company_name=company.name if company else "(empresa excluída)",
        company_phone=company.phone if company else None,
        niche_id=r.niche_id,
        niche_name=niche.name if niche else "",
        status=r.status,
        reason=r.reason,
        test_mode=r.test_mode,
        phone=r.phone,
        message=r.message,
        contact_id=r.contact_id,
        attempts=r.attempts,
        dispatched_at=r.dispatched_at,
        sent_at=r.sent_at,
        created_at=r.created_at,
    )


async def _item_out(db: AsyncSession, item: ProspectItem) -> ItemOut:
    return _to_out(item, await db.get(Company, item.company_id), await db.get(Niche, item.niche_id))


# --- Nichos -------------------------------------------------------------------------------


@router.get("/niches", response_model=list[NicheOut], summary="Nichos (roteiros de abordagem)")
async def list_niches(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[NicheOut]:
    counts = await service.niche_counts(db)
    return [await _niche_out(db, n, counts.get(n.id)) for n in await service.list_niches(db)]


@router.post("/niches", response_model=NicheOut, status_code=201, summary="Criar nicho")
async def create_niche(
    data: NicheIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)
) -> NicheOut:
    niche = await service.create_niche(db, data)
    await record_audit(
        db, action="niche.created", actor=user, entity_type="niche", entity_id=niche.id
    )
    await db.commit()
    return await _niche_out(db, niche)


@router.patch("/niches/{niche_id}", response_model=NicheOut, summary="Editar nicho")
async def update_niche(
    niche_id: uuid.UUID,
    data: NicheUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
) -> NicheOut:
    niche = await service.get_niche(db, niche_id)
    await service.update_niche(db, niche, data)
    await record_audit(
        db, action="niche.updated", actor=user, entity_type="niche", entity_id=niche.id
    )
    await db.commit()
    counts = await service.niche_counts(db)
    return await _niche_out(db, niche, counts.get(niche.id))


@router.delete(
    "/niches/{niche_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir nicho"
)
async def delete_niche(
    niche_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)
) -> Response:
    niche = await service.get_niche(db, niche_id)
    name = niche.name
    await service.delete_niche(db, niche)
    await record_audit(
        db,
        action="niche.deleted",
        actor=user,
        entity_type="niche",
        entity_id=niche_id,
        changes={"name": name},
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Fila ---------------------------------------------------------------------------------


@router.get("/items", response_model=ItemPage, summary="Fila de prospecção")
async def list_items(
    status_: str | None = Query(default=None, alias="status"),
    niche_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ItemPage:
    stmt = select(ProspectItem)
    if status_ in ITEM_STATUSES:
        stmt = stmt.where(ProspectItem.status == status_)
    if niche_id:
        stmt = stmt.where(ProspectItem.niche_id == niche_id)
    stmt = paginate(
        stmt,
        sort_col=ProspectItem.created_at,
        id_col=ProspectItem.id,
        descending=True,
        cursor=cursor,
        limit=limit,
    )
    rows, next_cursor = build_page(
        list((await db.execute(stmt)).scalars()), limit=limit, sort_attr="created_at"
    )
    companies = {
        c.id: c
        for c in (
            await db.execute(select(Company).where(Company.id.in_({r.company_id for r in rows})))
        ).scalars()
    }
    niches = {n.id: n for n in await service.list_niches(db)}
    items = [_to_out(r, companies.get(r.company_id), niches.get(r.niche_id)) for r in rows]
    return ItemPage(items=items, next_cursor=next_cursor)


@router.post("/items", response_model=EnqueueOut, summary="Pôr empresas na fila de um nicho")
async def enqueue(
    data: EnqueueIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)
) -> EnqueueOut:
    counts = await service.enqueue_many(db, data.company_ids, data.niche_id)
    await record_audit(
        db,
        action="prospecting.enqueued",
        actor=user,
        entity_type="niche",
        entity_id=data.niche_id,
        changes=counts,
    )
    await db.commit()
    return EnqueueOut(**counts)


@router.post("/items/{item_id}/cancel", status_code=204, summary="Tirar da fila")
async def cancel_item(
    item_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)
) -> Response:
    await service.cancel(db, await service.get_item(db, item_id))
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/items/cancel-queued", summary="Esvaziar a fila (itens ainda não enviados)")
async def cancel_queued(
    niche_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
) -> dict[str, int]:
    n = await service.cancel_all_queued(db, niche_id)
    await record_audit(db, action="prospecting.queue_cleared", actor=user, changes={"cancelled": n})
    await db.commit()
    return {"cancelled": n}


# Chamadas do n8n (API Key com escrita). Repetir a chamada não muda nada.


@router.post("/items/{item_id}/sent", response_model=ItemOut, summary="n8n: mensagem enviada")
async def item_sent(
    item_id: uuid.UUID,
    data: SentIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ItemOut:
    item = await service.mark_sent(
        db, await service.get_item(db, item_id), data.text, data.phone, user
    )
    await db.commit()
    return await _item_out(db, item)


@router.post("/items/{item_id}/skipped", response_model=ItemOut, summary="n8n: não abordado")
async def item_skipped(
    item_id: uuid.UUID,
    data: ReasonIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ItemOut:
    item = await service.get_item(db, item_id)
    await service.mark_closed(db, item, "skipped", data.reason)
    await db.commit()
    return await _item_out(db, item)


@router.post("/items/{item_id}/failed", response_model=ItemOut, summary="n8n: falha no envio")
async def item_failed(
    item_id: uuid.UUID,
    data: ReasonIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ItemOut:
    item = await service.get_item(db, item_id)
    await service.mark_closed(db, item, "failed", data.reason)
    await db.commit()
    return await _item_out(db, item)


# --- Configurações ------------------------------------------------------------------------


@router.get("/settings", response_model=SettingsOut, summary="Ritmo e modo teste")
async def get_settings(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> SettingsOut:
    out = await _settings_out(db)
    await db.commit()  # a linha nasce na primeira leitura
    return out


@router.put("/settings", response_model=SettingsOut, summary="Salvar ritmo e modo teste")
async def save_settings(
    data: SettingsIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)
) -> SettingsOut:
    await service.save_settings(db, data)
    await record_audit(
        db,
        action="prospecting.settings_saved",
        actor=user,
        changes=data.model_dump(exclude={"test_phone"}),
    )
    await db.commit()
    return await _settings_out(db)
