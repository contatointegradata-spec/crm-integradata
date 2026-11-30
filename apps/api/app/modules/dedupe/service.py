"""Deduplicação: encontra registros parecidos e mescla duplicados.

Critérios
- Contatos: mesmo e-mail, mesmo telefone ou nome muito parecido.
- Empresas: mesmo CNPJ, telefone, `google_place_id` ou nome muito parecido.

"Nome parecido" usa similaridade trigram (pg_trgm) no Postgres; no SQLite (testes)
cai para nome idêntico sem acentos.
"""

import uuid
from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, func, literal, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.core.errors import AppError
from app.core.text import fold
from app.modules.activities.models import Activity
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.companies.models import Company
from app.modules.companies.service import build_search_text as company_search_text
from app.modules.contacts.models import Contact, ContactEmail, ContactPhone
from app.modules.contacts.service import build_search_text as contact_search_text
from app.modules.tasks.models import Task

NAME_SIMILARITY = 0.6
# Comparar nomes é O(n²); acima disso, só os critérios exatos (e-mail, telefone, CNPJ).
MAX_ROWS_FOR_NAME_CHECK = 20000

REASON_LABELS = {
    "email": "Mesmo e-mail",
    "phone": "Mesmo telefone",
    "name": "Nome parecido",
    "cnpj": "Mesmo CNPJ",
    "place": "Mesmo local no Google",
}


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[uuid.UUID, uuid.UUID] = {}

    def find(self, x: uuid.UUID) -> uuid.UUID:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: uuid.UUID, b: uuid.UUID) -> None:
        self.parent[self.find(a)] = self.find(b)


def _group(
    pairs: list[tuple[uuid.UUID, uuid.UUID, str]],
) -> list[tuple[list[uuid.UUID], list[str]]]:
    uf = _UnionFind()
    for a, b, _ in pairs:
        uf.union(a, b)
    members: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    reasons: dict[uuid.UUID, set[str]] = defaultdict(set)
    for a, b, reason in pairs:
        root = uf.find(a)
        members[root] |= {a, b}
        reasons[root].add(reason)
    return [(sorted(m), sorted(reasons[r])) for r, m in members.items()]


async def _same_value_pairs(
    db: AsyncSession, column: Any, owner: Any, owner_alive: Any, reason: str
) -> list[tuple[uuid.UUID, uuid.UUID, str]]:
    """Pares de registros (vivos) que compartilham o mesmo valor em `column`."""
    stmt = (
        select(column, owner)
        .where(owner_alive, column.is_not(None))
        .where(
            column.in_(
                select(column)
                .where(owner_alive, column.is_not(None))
                .group_by(column)
                .having(func.count(func.distinct(owner)) > 1)
            )
        )
    )
    by_value: dict[str, set[uuid.UUID]] = defaultdict(set)
    for value, oid in (await db.execute(stmt)).all():
        by_value[value].add(oid)
    pairs = []
    for ids in by_value.values():
        ordered = sorted(ids)
        pairs += [(ordered[0], other, reason) for other in ordered[1:]]
    return pairs


async def _similar_name_pairs(
    db: AsyncSession, model: Any, *, same_city: bool = False
) -> list[tuple[uuid.UUID, uuid.UUID, str]]:
    alive = model.deleted_at.is_(None)
    total = await db.scalar(select(func.count()).select_from(model).where(alive))
    if not total or total > MAX_ROWS_FOR_NAME_CHECK:
        return []
    a, b = aliased(model), aliased(model)
    if db.get_bind().dialect.name == "postgresql":
        cond = func.similarity(func.lower(a.name), func.lower(b.name)) >= NAME_SIMILARITY
        stmt = select(a.id, b.id).join(b, and_(a.id < b.id, cond))
        stmt = stmt.where(a.deleted_at.is_(None), b.deleted_at.is_(None))
        if same_city:
            # Nome parecido só conta na mesma cidade (ou quando ambas estão sem cidade).
            stmt = stmt.where(
                func.coalesce(func.lower(a.city), "") == func.coalesce(func.lower(b.city), "")
            )
        return [(x, y, "name") for x, y in (await db.execute(stmt)).all()]
    # SQLite: compara o nome normalizado em Python
    city_col = model.city if same_city else literal("")
    rows = (await db.execute(select(model.id, model.name, city_col).where(alive))).all()
    by_name: dict[str, list[uuid.UUID]] = defaultdict(list)
    for oid, name, city in rows:
        by_name[f"{fold(name)}|{fold(city)}"].append(oid)
    pairs = []
    for ids in by_name.values():
        pairs += [(ids[0], other, "name") for other in ids[1:]]
    return pairs


async def contact_duplicate_groups(db: AsyncSession) -> list[tuple[list[Contact], list[str]]]:
    alive_ids = select(Contact.id).where(Contact.deleted_at.is_(None))
    pairs = await _same_value_pairs(
        db,
        ContactEmail.email,
        ContactEmail.contact_id,
        ContactEmail.contact_id.in_(alive_ids),
        "email",
    )
    pairs += await _same_value_pairs(
        db,
        ContactPhone.phone,
        ContactPhone.contact_id,
        ContactPhone.contact_id.in_(alive_ids),
        "phone",
    )
    pairs += await _similar_name_pairs(db, Contact)
    return await _load_groups(db, Contact, pairs)


async def company_duplicate_groups(db: AsyncSession) -> list[tuple[list[Company], list[str]]]:
    alive = Company.deleted_at.is_(None)
    pairs = await _same_value_pairs(db, Company.cnpj, Company.id, alive, "cnpj")
    pairs += await _same_value_pairs(db, Company.phone, Company.id, alive, "phone")
    pairs += await _same_value_pairs(db, Company.google_place_id, Company.id, alive, "place")
    pairs += await _similar_name_pairs(db, Company, same_city=True)
    return await _load_groups(db, Company, pairs)


async def _load_groups(db: AsyncSession, model: Any, pairs: list[Any]) -> list[Any]:
    groups = _group(pairs)
    ids = {i for members, _ in groups for i in members}
    if not ids:
        return []
    objs = {o.id: o for o in (await db.execute(select(model).where(model.id.in_(ids)))).scalars()}
    result = []
    for members, reasons in groups:
        # Mais antigo primeiro: é o candidato natural a "principal".
        items = sorted((objs[m] for m in members if m in objs), key=lambda o: o.created_at)
        if len(items) > 1:
            result.append((items, reasons))
    result.sort(key=lambda g: g[0][0].name.lower())
    return result


# --- Mesclar ----------------------------------------------------------------------------

_CONTACT_FILL = ("job_title", "company_id", "city", "state", "source", "owner_id", "legal_basis")
_COMPANY_FILL = (
    "legal_name",
    "cnpj",
    "email",
    "phone",
    "website",
    "instagram",
    "segment",
    "size",
    "address",
    "city",
    "state",
    "zip_code",
    "latitude",
    "longitude",
    "google_place_id",
    "rating",
    "reviews_count",
    "source",
    "owner_id",
)


def _merge_notes(target: Any, source: Any) -> None:
    if source.notes and source.notes != target.notes:
        target.notes = f"{target.notes}\n\n{source.notes}" if target.notes else source.notes


async def merge_contacts(
    db: AsyncSession, target_id: uuid.UUID, source_ids: list[uuid.UUID], actor: User
) -> Contact:
    target, sources = await _load_for_merge(db, Contact, target_id, source_ids, "Contato")
    emails = {e.email for e in target.emails}
    phones = {p.phone for p in target.phones}
    tags = {t.id for t in target.tags}
    for src in sources:
        for field in _CONTACT_FILL:
            if getattr(target, field) is None and getattr(src, field) is not None:
                setattr(target, field, getattr(src, field))
        if target.consent_status == "unknown" and src.consent_status != "unknown":
            target.consent_status, target.consent_at = src.consent_status, src.consent_at
        # opt-out vence sempre (LGPD): se alguma das fichas pediu para sair, respeita.
        if src.consent_status == "opt_out":
            target.consent_status, target.consent_at = "opt_out", src.consent_at
        target.custom_fields = {**src.custom_fields, **target.custom_fields}
        _merge_notes(target, src)
        for e in list(src.emails):
            if e.email not in emails:
                emails.add(e.email)
                target.emails.append(ContactEmail(email=e.email, label=e.label, is_primary=False))
        for p in list(src.phones):
            if p.phone not in phones:
                phones.add(p.phone)
                target.phones.append(
                    ContactPhone(
                        phone=p.phone, label=p.label, is_whatsapp=p.is_whatsapp, is_primary=False
                    )
                )
        target.tags = target.tags + [t for t in src.tags if t.id not in tags]
        tags |= {t.id for t in src.tags}
        if src.last_activity_at and (
            not target.last_activity_at or src.last_activity_at > target.last_activity_at
        ):
            target.last_activity_at = src.last_activity_at
        src.deleted_at = datetime.now(UTC)

    ids = [s.id for s in sources]
    for model in (Activity, Task):
        await db.execute(
            update(model)
            .where(model.contact_id.in_(ids))
            .values(contact_id=target.id)
            .execution_options(synchronize_session=False)
        )
    await db.flush()
    await db.refresh(target, ["company"])
    target.search_text = contact_search_text(target)
    await log_system_event(
        db,
        f"Mesclado com: {', '.join(s.name for s in sources)}",
        contact_id=target.id,
        company_id=target.company_id,
        actor=actor,
        meta={"merged_ids": [str(i) for i in ids]},
    )
    return target


async def merge_companies(
    db: AsyncSession, target_id: uuid.UUID, source_ids: list[uuid.UUID], actor: User
) -> Company:
    target, sources = await _load_for_merge(db, Company, target_id, source_ids, "Empresa")
    tags = {t.id for t in target.tags}
    for src in sources:
        cnpj = src.cnpj
        src.cnpj = None  # libera o CNPJ antes de copiar (evita "duplicado" com o próprio)
        for field in _COMPANY_FILL:
            value = cnpj if field == "cnpj" else getattr(src, field)
            if getattr(target, field) is None and value is not None:
                setattr(target, field, value)
        target.custom_fields = {**src.custom_fields, **target.custom_fields}
        _merge_notes(target, src)
        target.tags = target.tags + [t for t in src.tags if t.id not in tags]
        tags |= {t.id for t in src.tags}
        src.deleted_at = datetime.now(UTC)

    ids = [s.id for s in sources]
    for model in (Contact, Activity, Task):
        await db.execute(
            update(model)
            .where(model.company_id.in_(ids))
            .values(company_id=target.id)
            .execution_options(synchronize_session=False)
        )
    target.search_text = company_search_text(target)
    await db.flush()
    await log_system_event(
        db,
        f"Mesclada com: {', '.join(s.name for s in sources)}",
        company_id=target.id,
        actor=actor,
        meta={"merged_ids": [str(i) for i in ids]},
    )
    return target


async def _load_for_merge(
    db: AsyncSession, model: Any, target_id: uuid.UUID, source_ids: list[uuid.UUID], label: str
) -> tuple[Any, list[Any]]:
    source_ids = [i for i in dict.fromkeys(source_ids) if i != target_id]
    if not source_ids:
        raise AppError(422, "nothing_to_merge", "Escolha ao menos um registro para mesclar.")
    stmt = select(model).where(model.id.in_([target_id, *source_ids]), model.deleted_at.is_(None))
    found = {o.id: o for o in (await db.execute(stmt)).scalars()}
    if target_id not in found or any(i not in found for i in source_ids):
        raise AppError(404, "not_found", f"{label} não encontrado(a) ou já excluído(a).")
    return found[target_id], [found[i] for i in source_ids]
