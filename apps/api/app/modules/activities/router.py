import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import apply_changes
from app.core.db import get_db
from app.core.errors import AppError
from app.modules.activities import service
from app.modules.activities.models import MANUAL_KINDS
from app.modules.activities.schemas import ActivityIn, ActivityOut, ActivityUpdate
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User

router = APIRouter(prefix="/activities", tags=["timeline"])


@router.post(
    "", response_model=ActivityOut, status_code=201, summary="Registrar nota/ligação/reunião"
)
async def create_activity(
    data: ActivityIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> ActivityOut:
    activity = await service.create_activity(db, data, user)
    await record_audit(
        db, action="activity.created", actor=user, entity_type="activity", entity_id=activity.id
    )
    await db.commit()
    await db.refresh(activity, ["author"])
    return ActivityOut.model_validate(activity)


@router.patch("/{activity_id}", response_model=ActivityOut, summary="Editar registro manual")
async def update_activity(
    activity_id: uuid.UUID,
    data: ActivityUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ActivityOut:
    activity = await service.get_activity(db, activity_id)
    if activity.kind not in MANUAL_KINDS:
        raise AppError(403, "readonly_activity", "Eventos automáticos não podem ser editados.")
    values = {
        k: v for k, v in data.model_dump(exclude_unset=True).items() if k != "occurred_at" or v
    }
    changes = apply_changes(activity, values)
    if changes:
        await record_audit(
            db,
            action="activity.updated",
            actor=user,
            entity_type="activity",
            entity_id=activity.id,
            changes=changes,
        )
    await db.commit()
    await db.refresh(activity, ["author"])
    return ActivityOut.model_validate(activity)


@router.delete("/{activity_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir registro")
async def delete_activity(
    activity_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    activity = await service.get_activity(db, activity_id)
    if activity.kind not in MANUAL_KINDS:
        raise AppError(403, "readonly_activity", "Eventos automáticos não podem ser excluídos.")
    from datetime import UTC, datetime

    activity.deleted_at = datetime.now(UTC)
    await record_audit(
        db, action="activity.deleted", actor=user, entity_type="activity", entity_id=activity.id
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
