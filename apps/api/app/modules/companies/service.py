import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import apply_changes
from app.core.errors import AppError
from app.core.pagination import build_page, paginate
from app.core.text import digits, fold, format_cnpj
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.companies.models import Company
from app.modules.companies.schemas import CompanyIn, CompanyUpdate
from app.modules.contacts.models import Contact
from app.modules.custom_fields.service import validate_values
from app.modules.tags.models import Tag, company_tags
from app.modules.tags.service import resolve_tags

SORT_COLUMNS = {
    "name": Company.name,
    "created_at": Company.created_at,
    "updated_at": Company.updated_at,
}


def build_search_text(c: Company) -> str:
    parts = [c.name, c.legal_name, c.segment, c.city, c.instagram, c.email, c.website]
    if c.cnpj:
        parts += [c.cnpj, format_cnpj(c.cnpj)]
    if c.phone:
        parts += [digits(c.phone), digits(c.phone)[2:]]
    return fold(" ".join(p for p in parts if p))


@dataclass
class CompanyFilters:
    q: str | None = None
    tag_ids: list[uuid.UUID] = field(default_factory=list)
    owner_id: uuid.UUID | None = None
    segment: str | None = None
    city: str | None = None
    state: str | None = None


def apply_text_search(stmt: Select[Any], column: Any, q: str | None) -> Select[Any]:
    """Cada palavra precisa aparecer em `search_text` (sem acento, minúsculas)."""
    for token in fold(q).split():
        stmt = stmt.where(column.like(f"%{token}%"))
    return stmt


def filtered_query(filters: CompanyFilters) -> Select[Any]:
    stmt = select(Company).where(Company.deleted_at.is_(None))
    stmt = apply_text_search(stmt, Company.search_text, filters.q)
    for tag_id in filters.tag_ids:
        stmt = stmt.where(
            Company.id.in_(select(company_tags.c.company_id).where(company_tags.c.tag_id == tag_id))
        )
    if filters.owner_id:
        stmt = stmt.where(Company.owner_id == filters.owner_id)
    if filters.segment:
        stmt = stmt.where(func.lower(Company.segment) == filters.segment.lower())
    if filters.city:
        stmt = stmt.where(func.lower(Company.city) == filters.city.lower())
    if filters.state:
        stmt = stmt.where(Company.state == filters.state.upper())
    return stmt


async def list_companies(
    db: AsyncSession, filters: CompanyFilters, *, sort: str, cursor: str | None, limit: int
) -> tuple[list[Company], str | None, dict[uuid.UUID, int]]:
    attr = sort.lstrip("-")
    stmt = paginate(
        filtered_query(filters),
        sort_col=SORT_COLUMNS[attr],
        id_col=Company.id,
        descending=sort.startswith("-"),
        cursor=cursor,
        limit=limit,
    )
    rows = list((await db.execute(stmt)).scalars())
    items, next_cursor = build_page(rows, limit=limit, sort_attr=attr)
    return items, next_cursor, await contacts_count(db, [c.id for c in items])


async def contacts_count(db: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not ids:
        return {}
    stmt = (
        select(Contact.company_id, func.count())
        .where(Contact.company_id.in_(ids), Contact.deleted_at.is_(None))
        .group_by(Contact.company_id)
    )
    return {cid: int(n) for cid, n in (await db.execute(stmt)).all()}


async def get_company(db: AsyncSession, company_id: uuid.UUID) -> Company:
    company = await db.get(Company, company_id)
    if not company or company.deleted_at is not None:
        raise AppError(404, "not_found", "Empresa não encontrada.")
    return company


async def find_by_cnpj(
    db: AsyncSession, cnpj: str, exclude_id: uuid.UUID | None = None
) -> Company | None:
    stmt = select(Company).where(Company.cnpj == cnpj, Company.deleted_at.is_(None))
    if exclude_id:
        stmt = stmt.where(Company.id != exclude_id)
    return (await db.execute(stmt.limit(1))).scalar_one_or_none()


async def _ensure_unique_cnpj(
    db: AsyncSession, cnpj: str | None, exclude_id: uuid.UUID | None
) -> None:
    if cnpj and (other := await find_by_cnpj(db, cnpj, exclude_id)):
        raise AppError(
            409,
            "duplicate_cnpj",
            f"Já existe uma empresa com este CNPJ: {other.name}.",
            details={"id": str(other.id), "name": other.name},
        )


async def _ensure_owner(db: AsyncSession, owner_id: uuid.UUID | None) -> None:
    if owner_id and not await db.get(User, owner_id):
        raise AppError(422, "invalid_owner", "Responsável não encontrado.")


async def emit_tagged(db: AsyncSession, company: Company, tags: list[Tag]) -> None:
    """Evento `company.tagged` para cada tag NOVA da empresa.

    É o gatilho da prospecção por nicho: marcar empresas com a tag do nicho põe cada uma na
    fila de envio (a automação "Prospecção · <tag>" faz isso).
    """
    if not tags:
        return
    from app.modules.webhooks.service import emit_event  # import tardio: evita ciclo

    company_data = {
        "id": company.id,
        "name": company.name,
        "phone": company.phone,
        "segment": company.segment,
        "city": company.city,
        "state": company.state,
        "tags": [t.name for t in company.tags],
    }
    for tag in tags:
        await emit_event(
            db, "company.tagged", {"company": company_data, "tag": {"id": tag.id, "name": tag.name}}
        )


async def create_company(db: AsyncSession, data: CompanyIn, actor: User | None) -> Company:
    await _ensure_unique_cnpj(db, data.cnpj, None)
    await _ensure_owner(db, data.owner_id)
    values = data.model_dump(exclude={"tag_ids", "custom_fields"}, exclude_none=True)
    if actor:
        values.setdefault("owner_id", actor.id)  # quem cadastra vira o responsável
    company = Company(**values)
    company.custom_fields = await validate_values(db, "company", data.custom_fields)
    company.tags = await resolve_tags(db, ids=data.tag_ids or [])
    company.search_text = build_search_text(company)
    db.add(company)
    await db.flush()
    await log_system_event(db, "Empresa cadastrada", company_id=company.id, actor=actor)
    await emit_tagged(db, company, list(company.tags))
    return company


async def update_company(
    db: AsyncSession, company: Company, data: CompanyUpdate
) -> dict[str, dict[str, Any]]:
    values = data.model_dump(exclude_unset=True, exclude={"tag_ids", "custom_fields"})
    if values.get("name") is None:
        values.pop("name", None)  # nome não pode ser apagado
    if "cnpj" in values:
        await _ensure_unique_cnpj(db, values["cnpj"], company.id)
    if "owner_id" in values:
        await _ensure_owner(db, values["owner_id"])
    changes = apply_changes(company, values)
    if data.custom_fields is not None:
        new_cf = await validate_values(
            db, "company", data.custom_fields, current=company.custom_fields
        )
        changes.update(apply_changes(company, {"custom_fields": new_cf}))
    added: list[Tag] = []
    if data.tag_ids is not None:
        before = sorted(t.name for t in company.tags)
        before_ids = {t.id for t in company.tags}
        company.tags = await resolve_tags(db, ids=data.tag_ids)
        added = [t for t in company.tags if t.id not in before_ids]
        after = sorted(t.name for t in company.tags)
        if before != after:
            changes["tags"] = {"de": before, "para": after}
    company.search_text = build_search_text(company)
    await db.flush()
    await emit_tagged(db, company, added)
    return changes


async def soft_delete(db: AsyncSession, company: Company) -> None:
    company.deleted_at = datetime.now(UTC)
    await db.flush()


async def restore(db: AsyncSession, company_id: uuid.UUID) -> Company:
    company = await db.get(Company, company_id)
    if not company:
        raise AppError(404, "not_found", "Empresa não encontrada.")
    if company.cnpj:
        await _ensure_unique_cnpj(db, company.cnpj, company.id)
    company.deleted_at = None
    await db.flush()
    return company
