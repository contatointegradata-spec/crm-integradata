import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.custom_fields import service
from app.modules.custom_fields.schemas import (
    CustomFieldIn,
    CustomFieldOut,
    CustomFieldUpdate,
    Entity,
)

router = APIRouter(prefix="/custom-fields", tags=["custom-fields"])


@router.get("", response_model=list[CustomFieldOut], summary="Listar campos personalizados")
async def list_fields(
    entity: Entity | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[CustomFieldOut]:
    return [CustomFieldOut.model_validate(f) for f in await service.list_definitions(db, entity)]


@router.post("", response_model=CustomFieldOut, status_code=201, summary="Criar campo")
async def create_field(
    data: CustomFieldIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> CustomFieldOut:
    field = await service.create_definition(db, data)
    await record_audit(
        db,
        action="custom_field.created",
        actor=user,
        entity_type="custom_field",
        entity_id=field.id,
    )
    await db.commit()
    return CustomFieldOut.model_validate(field)


@router.patch("/{field_id}", response_model=CustomFieldOut, summary="Editar campo")
async def update_field(
    field_id: uuid.UUID,
    data: CustomFieldUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CustomFieldOut:
    field = await service.update_definition(db, await service.get_definition(db, field_id), data)
    await record_audit(
        db,
        action="custom_field.updated",
        actor=user,
        entity_type="custom_field",
        entity_id=field.id,
    )
    await db.commit()
    return CustomFieldOut.model_validate(field)


@router.delete("/{field_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir campo")
async def delete_field(
    field_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> Response:
    field = await service.get_definition(db, field_id)
    # Os valores já gravados nos registros ficam no JSON, mas deixam de ser exibidos.
    await db.delete(field)
    await record_audit(
        db,
        action="custom_field.deleted",
        actor=user,
        entity_type="custom_field",
        entity_id=field_id,
        changes={"key": field.key, "entity": field.entity},
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
