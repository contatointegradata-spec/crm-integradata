"""Endpoints chamados pelo n8n (agente do WhatsApp). Autenticação: API Key com escopo write."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.conversations import service
from app.modules.conversations.schemas import InboundIn, LeadSummary, OutboundIn, QualifyIn

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("/contact", response_model=LeadSummary, summary="Lead pelo telefone (com ou sem o 9)")
async def by_phone(
    phone: str = Query(min_length=8, max_length=30),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> LeadSummary:
    contact = await service.find_contact(db, phone)
    if contact is None:
        raise AppError(404, "not_found", "Nenhum contato com esse telefone.")
    return LeadSummary(**await service.summary(db, contact))


@router.post("/inbound", response_model=LeadSummary, summary="Mensagem recebida no WhatsApp")
async def inbound(
    data: InboundIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> LeadSummary:
    result = await service.inbound(db, data.phone, data.text, data.name, user)
    await db.commit()
    return LeadSummary(**result)


@router.post("/outbound", response_model=LeadSummary, summary="Mensagem enviada no WhatsApp")
async def outbound(
    data: OutboundIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> LeadSummary:
    result = await service.outbound(db, data.phone, data.text, data.kind, user)
    await db.commit()
    return LeadSummary(**result)


@router.post("/qualify", response_model=LeadSummary, summary="Lead qualificado pelo agente")
async def qualify(
    data: QualifyIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> LeadSummary:
    result = await service.qualify(db, data.phone, data.name, data.interest, data.notes, user)
    await db.commit()
    return LeadSummary(**result)
