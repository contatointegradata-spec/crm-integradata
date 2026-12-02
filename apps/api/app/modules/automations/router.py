import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_session_admin
from app.modules.auth.models import User
from app.modules.automations import service
from app.modules.automations.schemas import (
    AutomationIn,
    AutomationOut,
    AutomationUpdate,
    RunOut,
    TriggerInfo,
)

router = APIRouter(prefix="/automations", tags=["automations"])


@router.get("/triggers", response_model=list[TriggerInfo], summary="Gatilhos disponíveis")
async def triggers(_: User = Depends(get_current_user)) -> list[TriggerInfo]:
    return [
        TriggerInfo(
            key=key,
            label=info["label"],
            fields=[{"path": p, "label": label} for p, label in info["fields"]],
        )
        for key, info in service.TRIGGERS.items()
    ]


@router.get("", response_model=list[AutomationOut], summary="Listar automações")
async def list_automations(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[AutomationOut]:
    return [AutomationOut.model_validate(a) for a in await service.list_automations(db)]


@router.post("", response_model=AutomationOut, status_code=201, summary="Criar automação")
async def create_automation(
    data: AutomationIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> AutomationOut:
    automation = await service.create_automation(db, data)
    await record_audit(
        db,
        action="automation.created",
        actor=user,
        entity_type="automation",
        entity_id=automation.id,
    )
    await db.commit()
    return AutomationOut.model_validate(automation)


@router.patch("/{automation_id}", response_model=AutomationOut, summary="Editar automação")
async def update_automation(
    automation_id: uuid.UUID,
    data: AutomationUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> AutomationOut:
    automation = await service.get_automation(db, automation_id)
    await service.update_automation(db, automation, data)
    await record_audit(
        db,
        action="automation.updated",
        actor=user,
        entity_type="automation",
        entity_id=automation.id,
        changes={"fields": sorted(data.model_dump(exclude_unset=True))},
    )
    await db.commit()
    return AutomationOut.model_validate(automation)


@router.delete("/{automation_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir")
async def delete_automation(
    automation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> Response:
    automation = await service.get_automation(db, automation_id)
    await record_audit(
        db,
        action="automation.deleted",
        actor=user,
        entity_type="automation",
        entity_id=automation.id,
        changes={"name": automation.name},
    )
    await db.delete(automation)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/runs", response_model=list[RunOut], summary="Últimas execuções")
async def list_runs(
    automation_id: uuid.UUID | None = None,
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[RunOut]:
    return [RunOut.model_validate(r) for r in await service.list_runs(db, automation_id, limit)]
