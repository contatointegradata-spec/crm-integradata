import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import apply_changes
from app.core.errors import AppError
from app.core.pagination import build_page, paginate
from app.core.text import digits, fold
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.companies.models import Company
from app.modules.companies.schemas import CompanyIn
from app.modules.companies.service import apply_text_search, create_company
from app.modules.contacts.models import Contact, ContactEmail, ContactPhone
from app.modules.contacts.schemas import STATUS_LABELS, ContactIn, ContactUpdate, EmailIn, PhoneIn
from app.modules.custom_fields.service import validate_values
from app.modules.tags.models import contact_tags
from app.modules.tags.service import resolve_tags

SORT_COLUMNS = {
    "name": Contact.name,
    "created_at": Contact.created_at,
    "updated_at": Contact.updated_at,
    "last_activity_at": Contact.last_activity_at,
}


def build_search_text(c: Contact) -> str:
    parts: list[str | None] = [c.name, c.job_title, c.city, c.source]
    if c.company:
        parts.append(c.company.name)
    for e in c.emails:
        parts.append(e.email)
    for p in c.phones:
        d = digits(p.phone)
        parts += [d, d[2:]]  # com e sem o 55
    return fold(" ".join(p for p in parts if p))


@dataclass
class ContactFilters:
    q: str | None = None
    status: list[str] = field(default_factory=list)
    tag_ids: list[uuid.UUID] = field(default_factory=list)
    owner_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    city: str | None = None
    state: str | None = None
    source: str | None = None


def filtered_query(filters: ContactFilters) -> Select[Any]:
    stmt = select(Contact).where(Contact.deleted_at.is_(None))
    stmt = apply_text_search(stmt, Contact.search_text, filters.q)
    if filters.status:
        stmt = stmt.where(Contact.status.in_(filters.status))
    for tag_id in filters.tag_ids:
        stmt = stmt.where(
            Contact.id.in_(select(contact_tags.c.contact_id).where(contact_tags.c.tag_id == tag_id))
        )
    if filters.owner_id:
        stmt = stmt.where(Contact.owner_id == filters.owner_id)
    if filters.company_id:
        stmt = stmt.where(Contact.company_id == filters.company_id)
    if filters.city:
        stmt = stmt.where(func.lower(Contact.city) == filters.city.lower())
    if filters.state:
        stmt = stmt.where(Contact.state == filters.state.upper())
    if filters.source:
        stmt = stmt.where(func.lower(Contact.source) == filters.source.lower())
    return stmt


async def list_contacts(
    db: AsyncSession, filters: ContactFilters, *, sort: str, cursor: str | None, limit: int
) -> tuple[list[Contact], str | None]:
    attr = sort.lstrip("-")
    stmt = filtered_query(filters)
    if attr == "last_activity_at":
        # Coluna com nulos: o cursor não sabe comparar NULL, então só entram contatos com atividade.
        stmt = stmt.where(Contact.last_activity_at.is_not(None))
    stmt = paginate(
        stmt,
        sort_col=SORT_COLUMNS[attr],
        id_col=Contact.id,
        descending=sort.startswith("-"),
        cursor=cursor,
        limit=limit,
    )
    rows = list((await db.execute(stmt)).scalars())
    return build_page(rows, limit=limit, sort_attr=attr)


async def get_contact(db: AsyncSession, contact_id: uuid.UUID) -> Contact:
    contact = await db.get(Contact, contact_id)
    if not contact or contact.deleted_at is not None:
        raise AppError(404, "not_found", "Contato não encontrado.")
    return contact


# --- Duplicados ---------------------------------------------------------------------


async def find_by_emails_or_phones(
    db: AsyncSession,
    emails: list[str],
    phones: list[str],
    exclude_id: uuid.UUID | None = None,
) -> list[Contact]:
    ids: set[uuid.UUID] = set()
    if emails:
        ids |= set(
            (
                await db.execute(
                    select(ContactEmail.contact_id).where(ContactEmail.email.in_(emails))
                )
            ).scalars()
        )
    if phones:
        ids |= set(
            (
                await db.execute(
                    select(ContactPhone.contact_id).where(ContactPhone.phone.in_(phones))
                )
            ).scalars()
        )
    if exclude_id:
        ids.discard(exclude_id)
    if not ids:
        return []
    stmt = select(Contact).where(Contact.id.in_(ids), Contact.deleted_at.is_(None))
    return list((await db.execute(stmt)).scalars())


def _duplicate_error(found: list[Contact]) -> AppError:
    first = found[0]
    return AppError(
        409,
        "duplicate_contact",
        f"Já existe um contato com este e-mail ou telefone: {first.name}.",
        details={"matches": [{"id": str(c.id), "name": c.name} for c in found[:5]]},
    )


# --- Escrita ---------------------------------------------------------------------------


def _build_emails(items: list[EmailIn]) -> list[ContactEmail]:
    result: list[ContactEmail] = []
    seen: set[str] = set()
    for item in items:
        if not item.email or item.email in seen:
            continue
        seen.add(item.email)
        result.append(ContactEmail(email=item.email, label=item.label, is_primary=item.is_primary))
    _one_primary(result)
    return result


def _build_phones(items: list[PhoneIn]) -> list[ContactPhone]:
    result: list[ContactPhone] = []
    seen: set[str] = set()
    for item in items:
        if not item.phone or item.phone in seen:
            continue
        seen.add(item.phone)
        result.append(
            ContactPhone(
                phone=item.phone,
                label=item.label,
                is_whatsapp=item.is_whatsapp,
                is_primary=item.is_primary,
            )
        )
    _one_primary(result)
    return result


def _one_primary(items: list[Any]) -> None:
    """Garante exatamente um item principal (o primeiro marcado, ou o primeiro da lista)."""
    primary = next((i for i in items if i.is_primary), items[0] if items else None)
    for i in items:
        i.is_primary = i is primary


async def resolve_company(
    db: AsyncSession, company_id: uuid.UUID | None, company_name: str | None, actor: User | None
) -> Company | None:
    if company_id:
        company = await db.get(Company, company_id)
        if not company or company.deleted_at is not None:
            raise AppError(422, "invalid_company", "Empresa não encontrada.")
        return company
    if company_name:
        found = (
            await db.execute(
                select(Company)
                .where(
                    Company.deleted_at.is_(None), Company.search_text.like(f"{fold(company_name)}%")
                )
                .order_by(Company.created_at)
            )
        ).scalars()
        exact = next((c for c in found if fold(c.name) == fold(company_name)), None)
        return exact or await create_company(db, CompanyIn(name=company_name), actor)
    return None


async def create_contact(
    db: AsyncSession, data: ContactIn, actor: User | None, *, allow_duplicate: bool = False
) -> Contact:
    emails = _build_emails(data.emails or [])
    phones = _build_phones(data.phones or [])
    if not allow_duplicate:
        found = await find_by_emails_or_phones(
            db, [e.email for e in emails], [p.phone for p in phones]
        )
        if found:
            raise _duplicate_error(found)
    if data.owner_id and not await db.get(User, data.owner_id):
        raise AppError(422, "invalid_owner", "Responsável não encontrado.")

    values = data.model_dump(
        exclude={"emails", "phones", "tag_ids", "custom_fields", "company_name", "company_id"}
    )
    values = {k: v for k, v in values.items() if v is not None}
    values.setdefault("consent_status", "unknown")
    if actor:
        values.setdefault("owner_id", actor.id)  # quem cadastra vira o responsável
    contact = Contact(**values)
    if contact.consent_status != "unknown" and not contact.consent_at:
        contact.consent_at = datetime.now(UTC)
    company = await resolve_company(db, data.company_id, data.company_name, actor)
    contact.company_id = company.id if company else None
    contact.company = company
    contact.emails = emails
    contact.phones = phones
    contact.custom_fields = await validate_values(db, "contact", data.custom_fields)
    contact.tags = await resolve_tags(db, ids=data.tag_ids or [])
    contact.search_text = build_search_text(contact)
    db.add(contact)
    await db.flush()
    await log_system_event(
        db,
        "Contato cadastrado",
        contact_id=contact.id,
        company_id=contact.company_id,
        actor=actor,
        meta={"source": contact.source} if contact.source else None,
    )
    # Import tardio: webhooks.service importa os modelos de contato.
    from app.modules.webhooks.service import contact_data, emit_event

    await emit_event(db, "contact.created", await contact_data(db, contact))
    return contact


async def update_contact(
    db: AsyncSession, contact: Contact, data: ContactUpdate, actor: User | None
) -> dict[str, dict[str, Any]]:
    values = data.model_dump(
        exclude_unset=True,
        exclude={"emails", "phones", "tag_ids", "custom_fields", "company_name", "company_id"},
    )
    for required in ("name", "status", "consent_status"):
        if required in values and values[required] is None:
            values.pop(required)
    if values.get("owner_id") and not await db.get(User, values["owner_id"]):
        raise AppError(422, "invalid_owner", "Responsável não encontrado.")
    if (
        "consent_status" in values
        and values["consent_status"] != contact.consent_status
        and "consent_at" not in values
    ):
        values["consent_at"] = datetime.now(UTC)

    old_status = contact.status
    changes = apply_changes(contact, values)

    fields_set = data.model_fields_set
    if "company_id" in fields_set or "company_name" in fields_set:
        company = await resolve_company(db, data.company_id, data.company_name, actor)
        new_id = company.id if company else None
        if new_id != contact.company_id:
            changes["company_id"] = {
                "de": str(contact.company_id) if contact.company_id else None,
                "para": str(new_id) if new_id else None,
            }
            contact.company_id = new_id
            contact.company = company

    if data.emails is not None:
        emails = _build_emails(data.emails)
        before = [e.email for e in contact.emails]
        after = [e.email for e in emails]
        if before != after or [e.is_primary for e in contact.emails] != [
            e.is_primary for e in emails
        ]:
            if dup := await find_by_emails_or_phones(db, after, [], exclude_id=contact.id):
                raise _duplicate_error(dup)
            contact.emails = emails
            changes["emails"] = {"de": before, "para": after}
        else:
            for old, new in zip(contact.emails, emails, strict=True):
                old.label = new.label
    if data.phones is not None:
        phones = _build_phones(data.phones)
        before = [p.phone for p in contact.phones]
        after = [p.phone for p in phones]
        if dup := await find_by_emails_or_phones(
            db, [], [p for p in after if p not in before], exclude_id=contact.id
        ):
            raise _duplicate_error(dup)
        contact.phones = phones
        if before != after:
            changes["phones"] = {"de": before, "para": after}
    if data.custom_fields is not None:
        new_cf = await validate_values(
            db, "contact", data.custom_fields, current=contact.custom_fields
        )
        changes.update(apply_changes(contact, {"custom_fields": new_cf}))
    if data.tag_ids is not None:
        before_tags = sorted(t.name for t in contact.tags)
        contact.tags = await resolve_tags(db, ids=data.tag_ids)
        after_tags = sorted(t.name for t in contact.tags)
        if before_tags != after_tags:
            changes["tags"] = {"de": before_tags, "para": after_tags}

    contact.search_text = build_search_text(contact)
    await db.flush()

    if contact.status != old_status:
        await log_system_event(
            db,
            f"Status alterado: {STATUS_LABELS[old_status]} → {STATUS_LABELS[contact.status]}",
            contact_id=contact.id,
            company_id=contact.company_id,
            actor=actor,
            meta={"from": old_status, "to": contact.status},
        )
    return changes


async def soft_delete(db: AsyncSession, contact: Contact) -> None:
    contact.deleted_at = datetime.now(UTC)
    await db.flush()


async def restore(db: AsyncSession, contact_id: uuid.UUID) -> Contact:
    contact = await db.get(Contact, contact_id)
    if not contact:
        raise AppError(404, "not_found", "Contato não encontrado.")
    contact.deleted_at = None
    await db.flush()
    return contact
