import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.bulk import BulkIn, BulkOut
from app.core.csv_export import csv_response
from app.core.db import get_db
from app.core.pagination import Page
from app.core.text import format_phone
from app.modules.activities.schemas import ActivityOut
from app.modules.activities.service import timeline
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.bulk import run_bulk
from app.modules.contacts import service
from app.modules.contacts.models import CONTACT_STATUSES, Contact
from app.modules.contacts.schemas import (
    STATUS_LABELS,
    ContactIn,
    ContactOut,
    ContactSort,
    ContactStatus,
    ContactUpdate,
)
from app.modules.custom_fields.service import list_definitions

router = APIRouter(prefix="/contacts", tags=["contacts"])


def filters_dep(
    q: str | None = Query(default=None, max_length=200, description="Nome, e-mail, telefone..."),
    status: list[ContactStatus] = Query(default_factory=list),
    tag_id: list[uuid.UUID] = Query(default_factory=list),
    owner_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    city: str | None = None,
    state: str | None = None,
    source: str | None = None,
) -> service.ContactFilters:
    return service.ContactFilters(
        q=q,
        status=list(status),
        tag_ids=tag_id,
        owner_id=owner_id,
        company_id=company_id,
        city=city,
        state=state,
        source=source,
    )


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[ContactOut], summary="Listar contatos")
async def list_contacts(
    filters: service.ContactFilters = Depends(filters_dep),
    sort: ContactSort = "-created_at",
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Page[ContactOut]:
    items, next_cursor = await service.list_contacts(
        db, filters, sort=sort, cursor=cursor, limit=limit
    )
    return Page(items=[ContactOut.model_validate(c) for c in items], next_cursor=next_cursor)


@router.get("/export.csv", summary="Exportar contatos (CSV)")
async def export_contacts(
    filters: service.ContactFilters = Depends(filters_dep),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    fields = await list_definitions(db, "contact")
    rows = (await db.execute(service.filtered_query(filters).order_by(Contact.name))).scalars()
    header = [
        "id",
        "nome",
        "email",
        "emails_adicionais",
        "telefone",
        "whatsapp",
        "telefones_adicionais",
        "cargo",
        "empresa",
        "cidade",
        "uf",
        "status",
        "origem",
        "responsavel",
        "tags",
        "base_legal",
        "consentimento",
        "criado_em",
        *[f"cf_{f.key}" for f in fields],
    ]
    data = []
    for c in rows:
        primary_phone = c.phones[0] if c.phones else None
        data.append(
            [
                c.id,
                c.name,
                c.emails[0].email if c.emails else None,
                [e.email for e in c.emails[1:]],
                format_phone(primary_phone.phone) if primary_phone else None,
                primary_phone.is_whatsapp if primary_phone else None,
                [format_phone(p.phone) for p in c.phones[1:]],
                c.job_title,
                c.company.name if c.company else None,
                c.city,
                c.state,
                STATUS_LABELS.get(c.status, c.status),
                c.source,
                c.owner.name if c.owner else None,
                [t.name for t in c.tags],
                c.legal_basis,
                c.consent_status,
                c.created_at,
                *[c.custom_fields.get(f.key) for f in fields],
            ]
        )
    await record_audit(db, action="contact.exported", actor=user, changes={"rows": len(data)})
    await db.commit()
    return csv_response("contatos.csv", header, data)


@router.post("", response_model=ContactOut, status_code=201, summary="Criar contato")
async def create_contact(
    data: ContactIn,
    request: Request,
    allow_duplicate: bool = Query(
        default=False, description="Cria mesmo se já houver contato com o mesmo e-mail/telefone"
    ),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContactOut:
    contact = await service.create_contact(db, data, user, allow_duplicate=allow_duplicate)
    await record_audit(
        db,
        action="contact.created",
        actor=user,
        entity_type="contact",
        entity_id=contact.id,
        ip=_ip(request),
    )
    await db.commit()
    return ContactOut.model_validate(contact)


@router.post("/bulk", response_model=BulkOut, summary="Ação em massa")
async def bulk(
    data: BulkIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> BulkOut:
    n = await run_bulk(db, Contact, data, user, entity="contact", allowed_status=CONTACT_STATUSES)
    await db.commit()
    return BulkOut(affected=n)


@router.get("/{contact_id}", response_model=ContactOut, summary="Detalhe do contato")
async def get_contact(
    contact_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> ContactOut:
    return ContactOut.model_validate(await service.get_contact(db, contact_id))


@router.patch("/{contact_id}", response_model=ContactOut, summary="Editar contato")
async def update_contact(
    contact_id: uuid.UUID,
    data: ContactUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContactOut:
    contact = await service.get_contact(db, contact_id)
    changes = await service.update_contact(db, contact, data, user)
    if changes:
        await record_audit(
            db,
            action="contact.updated",
            actor=user,
            entity_type="contact",
            entity_id=contact.id,
            changes=changes,
            ip=_ip(request),
        )
    await db.commit()
    await db.refresh(contact)
    return ContactOut.model_validate(contact)


@router.delete("/{contact_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir (lixeira)")
async def delete_contact(
    contact_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    contact = await service.get_contact(db, contact_id)
    await service.soft_delete(db, contact)
    await record_audit(
        db,
        action="contact.deleted",
        actor=user,
        entity_type="contact",
        entity_id=contact.id,
        ip=_ip(request),
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{contact_id}/restore", response_model=ContactOut, summary="Desfazer exclusão")
async def restore_contact(
    contact_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContactOut:
    contact = await service.restore(db, contact_id)
    await record_audit(
        db, action="contact.restored", actor=user, entity_type="contact", entity_id=contact.id
    )
    await db.commit()
    return ContactOut.model_validate(contact)


@router.get("/{contact_id}/timeline", response_model=Page[ActivityOut], summary="Timeline")
async def contact_timeline(
    contact_id: uuid.UUID,
    cursor: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Page[ActivityOut]:
    await service.get_contact(db, contact_id)
    items, next_cursor = await timeline(db, contact_id=contact_id, cursor=cursor, limit=limit)
    return Page(items=[ActivityOut.model_validate(a) for a in items], next_cursor=next_cursor)
