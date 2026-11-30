import uuid
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.tags.models import Tag, company_tags, contact_tags


def clean_name(name: str) -> str:
    return " ".join(name.split())[:60]


async def list_tags_with_usage(db: AsyncSession) -> list[tuple[Tag, int, int]]:
    contacts = (
        select(contact_tags.c.tag_id, func.count().label("n"))
        .group_by(contact_tags.c.tag_id)
        .subquery()
    )
    companies = (
        select(company_tags.c.tag_id, func.count().label("n"))
        .group_by(company_tags.c.tag_id)
        .subquery()
    )
    stmt = (
        select(Tag, func.coalesce(contacts.c.n, 0), func.coalesce(companies.c.n, 0))
        .outerjoin(contacts, contacts.c.tag_id == Tag.id)
        .outerjoin(companies, companies.c.tag_id == Tag.id)
        .order_by(func.lower(Tag.name))
    )
    return [(t, int(c), int(e)) for t, c, e in (await db.execute(stmt)).all()]


async def get_by_name(db: AsyncSession, name: str) -> Tag | None:
    return await db.scalar(select(Tag).where(func.lower(Tag.name) == clean_name(name).lower()))


async def create_tag(db: AsyncSession, name: str, color: str = "neutral") -> Tag:
    name = clean_name(name)
    if await get_by_name(db, name):
        raise AppError(409, "tag_exists", f"A tag “{name}” já existe.")
    tag = Tag(name=name, color=color)
    db.add(tag)
    await db.flush()
    return tag


async def get_tag(db: AsyncSession, tag_id: uuid.UUID) -> Tag:
    tag = await db.get(Tag, tag_id)
    if not tag:
        raise AppError(404, "not_found", "Tag não encontrada.")
    return tag


async def rename_tag(db: AsyncSession, tag: Tag, name: str | None, color: str | None) -> Tag:
    if name is not None:
        name = clean_name(name)
        other = await get_by_name(db, name)
        if other and other.id != tag.id:
            raise AppError(409, "tag_exists", f"A tag “{name}” já existe.")
        tag.name = name
    if color is not None:
        tag.color = color
    await db.flush()
    return tag


async def resolve_tags(
    db: AsyncSession, *, ids: Iterable[uuid.UUID] = (), names: Iterable[str] = ()
) -> list[Tag]:
    """Converte ids e/ou nomes em Tags. Nomes novos viram tags (útil no CSV e na captura)."""
    result: dict[uuid.UUID, Tag] = {}
    id_list = list(dict.fromkeys(ids))
    if id_list:
        found = list((await db.execute(select(Tag).where(Tag.id.in_(id_list)))).scalars())
        if len(found) != len(id_list):
            raise AppError(422, "invalid_tags", "Uma ou mais tags não existem.")
        result.update({t.id: t for t in found})
    for raw in names:
        name = clean_name(raw)
        if not name:
            continue
        tag = await get_by_name(db, name)
        if tag is None:
            tag = Tag(name=name, color="neutral")
            db.add(tag)
            await db.flush()
        result[tag.id] = tag
    return list(result.values())
