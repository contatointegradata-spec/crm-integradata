import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.catalog.models import Service
from app.modules.catalog.schemas import ServiceIn, ServiceUpdate


async def list_services(db: AsyncSession, *, active_only: bool = False) -> list[Service]:
    stmt = select(Service).order_by(Service.position, Service.name)
    if active_only:
        stmt = stmt.where(Service.is_active.is_(True))
    return list((await db.execute(stmt)).scalars())


async def get_service(db: AsyncSession, service_id: uuid.UUID) -> Service:
    found = await db.get(Service, service_id)
    if found is None:
        raise AppError(404, "not_found", "Serviço não encontrado.")
    return found


async def _by_name(db: AsyncSession, name: str) -> Service | None:
    return await db.scalar(select(Service).where(func.lower(Service.name) == name.casefold()))


async def create_service(db: AsyncSession, data: ServiceIn) -> Service:
    if await _by_name(db, data.name):
        raise AppError(409, "duplicate", "Já existe um serviço com esse nome.")
    item = Service(**data.model_dump())
    db.add(item)
    await db.flush()
    return item


async def update_service(db: AsyncSession, item: Service, data: ServiceUpdate) -> Service:
    changes = data.model_dump(exclude_unset=True)
    new_name: str = changes.get("name") or item.name
    renamed = new_name.casefold() != item.name.casefold()
    if renamed and await _by_name(db, new_name):
        raise AppError(409, "duplicate", "Já existe um serviço com esse nome.")
    for key, value in changes.items():
        setattr(item, key, value)
    await db.flush()
    return item


async def bulk_upsert(db: AsyncSession, items: list[ServiceIn]) -> dict[str, int]:
    counts = {"created": 0, "updated": 0}
    for data in items:
        found = await _by_name(db, data.name)
        if found is None:
            db.add(Service(**data.model_dump()))
            counts["created"] += 1
        else:
            for key, value in data.model_dump(exclude_unset=True).items():
                setattr(found, key, value)
            counts["updated"] += 1
        await db.flush()
    return counts
