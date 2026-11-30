import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.companies.schemas import CompanyOut
from app.modules.contacts.schemas import ContactOut
from app.modules.dedupe import service

router = APIRouter(tags=["dedupe"])


class ContactGroup(BaseModel):
    reasons: list[str]
    items: list[ContactOut]


class CompanyGroup(BaseModel):
    reasons: list[str]
    items: list[CompanyOut]


class MergeIn(BaseModel):
    target_id: uuid.UUID
    source_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)


@router.get(
    "/duplicates/contacts", response_model=list[ContactGroup], summary="Contatos duplicados"
)
async def contact_duplicates(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[ContactGroup]:
    groups = await service.contact_duplicate_groups(db)
    return [
        ContactGroup(reasons=reasons, items=[ContactOut.model_validate(c) for c in items])
        for items, reasons in groups
    ]


@router.get(
    "/duplicates/companies", response_model=list[CompanyGroup], summary="Empresas duplicadas"
)
async def company_duplicates(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[CompanyGroup]:
    groups = await service.company_duplicate_groups(db)
    return [
        CompanyGroup(reasons=reasons, items=[CompanyOut.model_validate(c) for c in items])
        for items, reasons in groups
    ]


@router.post("/contacts/merge", response_model=ContactOut, summary="Mesclar contatos")
async def merge_contacts(
    data: MergeIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> ContactOut:
    target = await service.merge_contacts(db, data.target_id, data.source_ids, user)
    await record_audit(
        db,
        action="contact.merged",
        actor=user,
        entity_type="contact",
        entity_id=target.id,
        changes={"merged_ids": [str(i) for i in data.source_ids]},
    )
    await db.commit()
    await db.refresh(target)
    return ContactOut.model_validate(target)


@router.post("/companies/merge", response_model=CompanyOut, summary="Mesclar empresas")
async def merge_companies(
    data: MergeIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> CompanyOut:
    target = await service.merge_companies(db, data.target_id, data.source_ids, user)
    await record_audit(
        db,
        action="company.merged",
        actor=user,
        entity_type="company",
        entity_id=target.id,
        changes={"merged_ids": [str(i) for i in data.source_ids]},
    )
    await db.commit()
    await db.refresh(target)
    return CompanyOut.model_validate(target)
