"""Ações em massa (tabela com seleção) para contatos e empresas."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.bulk import BulkIn
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.models import User
from app.modules.tags.service import resolve_tags


async def run_bulk(
    db: AsyncSession,
    model: Any,
    data: BulkIn,
    actor: User,
    *,
    entity: str,
    allowed_status: tuple[str, ...] = (),
    on_change: Any = None,
) -> int:
    """Aplica a ação a cada registro. `on_change(obj)` recalcula campos derivados (search_text)."""
    stmt = select(model).where(model.id.in_(data.ids))
    if data.action == "restore":
        stmt = stmt.where(model.deleted_at.is_not(None))
    else:
        stmt = stmt.where(model.deleted_at.is_(None))
    objs = list((await db.execute(stmt)).scalars())

    tags = await resolve_tags(db, ids=data.tag_ids) if data.tag_ids else []
    if data.action in ("add_tags", "remove_tags") and not tags:
        raise AppError(422, "tags_required", "Escolha ao menos uma tag.")
    if data.action == "set_owner" and data.owner_id and not await db.get(User, data.owner_id):
        raise AppError(422, "invalid_owner", "Responsável não encontrado.")
    if data.action == "set_status" and data.status not in allowed_status:
        raise AppError(422, "invalid_status", "Status inválido.")

    now = datetime.now(UTC)
    tagged: list[tuple[Any, list[Any]]] = []  # (empresa, tags novas) para o company.tagged
    for obj in objs:
        if data.action == "delete":
            obj.deleted_at = now
        elif data.action == "restore":
            obj.deleted_at = None
        elif data.action == "add_tags":
            current = {t.id for t in obj.tags}
            new = [t for t in tags if t.id not in current]
            obj.tags = obj.tags + new
            if new:
                tagged.append((obj, new))
        elif data.action == "remove_tags":
            remove = {t.id for t in tags}
            obj.tags = [t for t in obj.tags if t.id not in remove]
        elif data.action == "set_owner":
            obj.owner_id = data.owner_id
        elif data.action == "set_status":
            obj.status = data.status
        if on_change:
            on_change(obj)

    await record_audit(
        db,
        action=f"{entity}.bulk_{data.action}",
        actor=actor,
        entity_type=entity,
        changes={
            "ids": [str(o.id) for o in objs],
            "tag_ids": [str(t) for t in data.tag_ids] or None,
            "owner_id": str(data.owner_id) if data.owner_id else None,
            "status": data.status,
        },
    )
    await db.flush()
    if entity == "company":
        from app.modules.companies.service import emit_tagged  # import tardio: evita ciclo

        for company, new_tags in tagged:
            await emit_tagged(db, company, new_tags)
    return len(objs)
