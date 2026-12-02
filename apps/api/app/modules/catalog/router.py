import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_admin
from app.modules.auth.models import User
from app.modules.catalog import service
from app.modules.catalog.schemas import BulkIn, BulkOut, ServiceIn, ServiceOut, ServiceUpdate

router = APIRouter(prefix="/services", tags=["catalog"])


@router.get("", response_model=list[ServiceOut], summary="Catálogo de serviços")
async def list_services(
    active: bool = False,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[ServiceOut]:
    return [
        ServiceOut.model_validate(s) for s in await service.list_services(db, active_only=active)
    ]


@router.post("", response_model=ServiceOut, status_code=201, summary="Criar serviço")
async def create_service(
    data: ServiceIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)
) -> ServiceOut:
    item = await service.create_service(db, data)
    await record_audit(
        db, action="service.created", actor=user, entity_type="service", entity_id=item.id
    )
    await db.commit()
    return ServiceOut.model_validate(item)


@router.post("/bulk", response_model=BulkOut, summary="Importar serviços em lote")
async def bulk(
    data: BulkIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)
) -> BulkOut:
    counts = await service.bulk_upsert(db, data.items)
    await record_audit(db, action="service.bulk", actor=user, entity_type="service", changes=counts)
    await db.commit()
    return BulkOut(**counts)


@router.patch("/{service_id}", response_model=ServiceOut, summary="Editar serviço")
async def update_service(
    service_id: uuid.UUID,
    data: ServiceUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
) -> ServiceOut:
    item = await service.update_service(db, await service.get_service(db, service_id), data)
    await record_audit(
        db, action="service.updated", actor=user, entity_type="service", entity_id=item.id
    )
    await db.commit()
    return ServiceOut.model_validate(item)


@router.delete("/{service_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir serviço")
async def delete_service(
    service_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)
) -> Response:
    item = await service.get_service(db, service_id)
    await db.delete(item)
    await record_audit(
        db,
        action="service.deleted",
        actor=user,
        entity_type="service",
        entity_id=service_id,
        changes={"name": item.name},
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
