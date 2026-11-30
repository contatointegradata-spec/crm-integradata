import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.tags import service
from app.modules.tags.schemas import TagIn, TagOut, TagUpdate, TagWithUsage

router = APIRouter(prefix="/tags", tags=["tags"])


@router.get("", response_model=list[TagWithUsage], summary="Listar tags (com uso)")
async def list_tags(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[TagWithUsage]:
    return [
        TagWithUsage(id=t.id, name=t.name, color=t.color, contacts_count=c, companies_count=e)
        for t, c, e in await service.list_tags_with_usage(db)
    ]


@router.post("", response_model=TagOut, status_code=201, summary="Criar tag")
async def create_tag(
    data: TagIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> TagOut:
    tag = await service.create_tag(db, data.name, data.color)
    await record_audit(db, action="tag.created", actor=user, entity_type="tag", entity_id=tag.id)
    await db.commit()
    return TagOut.model_validate(tag)


@router.patch("/{tag_id}", response_model=TagOut, summary="Renomear / mudar cor")
async def update_tag(
    tag_id: uuid.UUID,
    data: TagUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TagOut:
    tag = await service.rename_tag(db, await service.get_tag(db, tag_id), data.name, data.color)
    await record_audit(db, action="tag.updated", actor=user, entity_type="tag", entity_id=tag.id)
    await db.commit()
    return TagOut.model_validate(tag)


@router.delete("/{tag_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir tag")
async def delete_tag(
    tag_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> Response:
    tag = await service.get_tag(db, tag_id)
    await db.delete(tag)
    await record_audit(
        db,
        action="tag.deleted",
        actor=user,
        entity_type="tag",
        entity_id=tag_id,
        changes={"name": tag.name},
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
