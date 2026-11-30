import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.bulk import BulkIn, BulkOut
from app.core.csv_export import csv_response
from app.core.db import get_db
from app.core.pagination import Page
from app.core.text import format_cnpj, format_phone
from app.modules.activities.schemas import ActivityOut
from app.modules.activities.service import timeline
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.bulk import run_bulk
from app.modules.companies import service
from app.modules.companies.models import Company
from app.modules.companies.schemas import CompanyIn, CompanyOut, CompanySort, CompanyUpdate

router = APIRouter(prefix="/companies", tags=["companies"])


def filters_dep(
    q: str | None = Query(
        default=None, max_length=200, description="Busca (nome, CNPJ, cidade...)"
    ),
    tag_id: list[uuid.UUID] = Query(default_factory=list),
    owner_id: uuid.UUID | None = None,
    segment: str | None = None,
    city: str | None = None,
    state: str | None = None,
) -> service.CompanyFilters:
    return service.CompanyFilters(
        q=q, tag_ids=tag_id, owner_id=owner_id, segment=segment, city=city, state=state
    )


def _out(company: Company, contacts: int = 0) -> CompanyOut:
    out = CompanyOut.model_validate(company)
    out.contacts_count = contacts
    return out


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("", response_model=Page[CompanyOut], summary="Listar empresas")
async def list_companies(
    filters: service.CompanyFilters = Depends(filters_dep),
    sort: CompanySort = "name",
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Page[CompanyOut]:
    items, next_cursor, counts = await service.list_companies(
        db, filters, sort=sort, cursor=cursor, limit=limit
    )
    return Page(items=[_out(c, counts.get(c.id, 0)) for c in items], next_cursor=next_cursor)


@router.get("/export.csv", summary="Exportar empresas (CSV)")
async def export_companies(
    filters: service.CompanyFilters = Depends(filters_dep),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    rows = (await db.execute(service.filtered_query(filters).order_by(Company.name))).scalars()
    header = [
        "id",
        "nome",
        "razao_social",
        "cnpj",
        "email",
        "telefone",
        "site",
        "instagram",
        "segmento",
        "porte",
        "endereco",
        "cidade",
        "uf",
        "cep",
        "origem",
        "responsavel",
        "tags",
        "criado_em",
    ]
    data = [
        [
            c.id,
            c.name,
            c.legal_name,
            format_cnpj(c.cnpj) if c.cnpj else None,
            c.email,
            format_phone(c.phone) if c.phone else None,
            c.website,
            c.instagram,
            c.segment,
            c.size,
            c.address,
            c.city,
            c.state,
            c.zip_code,
            c.source,
            c.owner.name if c.owner else None,
            [t.name for t in c.tags],
            c.created_at,
        ]
        for c in rows
    ]
    await record_audit(db, action="company.exported", actor=user, changes={"rows": len(data)})
    await db.commit()
    return csv_response("empresas.csv", header, data)


@router.post("", response_model=CompanyOut, status_code=201, summary="Criar empresa")
async def create_company(
    data: CompanyIn,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CompanyOut:
    company = await service.create_company(db, data, user)
    await record_audit(
        db,
        action="company.created",
        actor=user,
        entity_type="company",
        entity_id=company.id,
        ip=_ip(request),
    )
    await db.commit()
    return _out(company)


@router.post("/bulk", response_model=BulkOut, summary="Ação em massa")
async def bulk(
    data: BulkIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> BulkOut:
    def refresh(obj: Company) -> None:
        obj.search_text = service.build_search_text(obj)

    n = await run_bulk(db, Company, data, user, entity="company", on_change=refresh)
    await db.commit()
    return BulkOut(affected=n)


@router.get("/{company_id}", response_model=CompanyOut, summary="Detalhe da empresa")
async def get_company(
    company_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> CompanyOut:
    company = await service.get_company(db, company_id)
    counts = await service.contacts_count(db, [company.id])
    return _out(company, counts.get(company.id, 0))


@router.patch("/{company_id}", response_model=CompanyOut, summary="Editar empresa")
async def update_company(
    company_id: uuid.UUID,
    data: CompanyUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CompanyOut:
    company = await service.get_company(db, company_id)
    changes = await service.update_company(db, company, data)
    if changes:
        await record_audit(
            db,
            action="company.updated",
            actor=user,
            entity_type="company",
            entity_id=company.id,
            changes=changes,
            ip=_ip(request),
        )
    await db.commit()
    await db.refresh(company)
    counts = await service.contacts_count(db, [company.id])
    return _out(company, counts.get(company.id, 0))


@router.delete("/{company_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir (lixeira)")
async def delete_company(
    company_id: uuid.UUID,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    company = await service.get_company(db, company_id)
    await service.soft_delete(db, company)
    await record_audit(
        db,
        action="company.deleted",
        actor=user,
        entity_type="company",
        entity_id=company.id,
        ip=_ip(request),
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{company_id}/restore", response_model=CompanyOut, summary="Desfazer exclusão")
async def restore_company(
    company_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CompanyOut:
    company = await service.restore(db, company_id)
    await record_audit(
        db, action="company.restored", actor=user, entity_type="company", entity_id=company.id
    )
    await db.commit()
    return _out(company)


@router.get("/{company_id}/timeline", response_model=Page[ActivityOut], summary="Timeline")
async def company_timeline(
    company_id: uuid.UUID,
    cursor: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Page[ActivityOut]:
    from app.modules.contacts.models import Contact

    await service.get_company(db, company_id)
    items, next_cursor = await timeline(db, company_id=company_id, cursor=cursor, limit=limit)
    # Nome do contato nas atividades dele (a timeline da empresa mistura vários contatos).
    contact_ids = {a.contact_id for a in items if a.contact_id}
    names: dict[uuid.UUID, str] = {}
    for cid in contact_ids:
        contact = await db.get(Contact, cid)
        if contact:
            names[cid] = contact.name
    out = []
    for a in items:
        item = ActivityOut.model_validate(a)
        item.contact_name = names.get(a.contact_id) if a.contact_id else None
        out.append(item)
    return Page(items=out, next_cursor=next_cursor)
