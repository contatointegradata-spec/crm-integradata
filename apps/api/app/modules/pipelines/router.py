import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import apply_changes
from app.core.db import get_db
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.pipelines import service
from app.modules.pipelines.schemas import (
    PipelineIn,
    PipelineOut,
    PipelineUpdate,
    StageIn,
    StageOrderIn,
    StageOut,
    StageUpdate,
)

router = APIRouter(tags=["pipelines"])


@router.get("/pipelines", response_model=list[PipelineOut], summary="Pipelines e etapas")
async def list_pipelines(
    include_archived: bool = False,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[PipelineOut]:
    pipelines = await service.list_pipelines(db, include_archived)
    await db.commit()  # grava os pipelines padrão na primeira vez
    return [PipelineOut.model_validate(p) for p in pipelines]


@router.post("/pipelines", response_model=PipelineOut, status_code=201, summary="Criar pipeline")
async def create_pipeline(
    data: PipelineIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> PipelineOut:
    pipeline = await service.create_pipeline(db, data)
    await record_audit(
        db, action="pipeline.created", actor=user, entity_type="pipeline", entity_id=pipeline.id
    )
    await db.commit()
    return PipelineOut.model_validate(pipeline)


@router.patch("/pipelines/{pipeline_id}", response_model=PipelineOut, summary="Editar pipeline")
async def update_pipeline(
    pipeline_id: uuid.UUID,
    data: PipelineUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PipelineOut:
    pipeline = await service.get_pipeline(db, pipeline_id)
    changes = apply_changes(pipeline, data.model_dump(exclude_unset=True, exclude_none=True))
    if changes:
        await record_audit(
            db,
            action="pipeline.updated",
            actor=user,
            entity_type="pipeline",
            entity_id=pipeline.id,
            changes=changes,
        )
    await db.commit()
    return PipelineOut.model_validate(pipeline)


@router.delete("/pipelines/{pipeline_id}", status_code=204, summary="Excluir pipeline vazio")
async def delete_pipeline(
    pipeline_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    pipeline = await service.get_pipeline(db, pipeline_id)
    if await service.count_opportunities(db, pipeline_id=pipeline.id):
        raise AppError(
            409, "pipeline_in_use", "Este pipeline tem oportunidades. Arquive-o em vez de excluir."
        )
    await db.delete(pipeline)
    await record_audit(
        db,
        action="pipeline.deleted",
        actor=user,
        entity_type="pipeline",
        entity_id=pipeline_id,
        changes={"name": pipeline.name},
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/pipelines/{pipeline_id}/stages", response_model=StageOut, status_code=201)
async def add_stage(
    pipeline_id: uuid.UUID,
    data: StageIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StageOut:
    stage = await service.add_stage(db, await service.get_pipeline(db, pipeline_id), data)
    await record_audit(
        db, action="stage.created", actor=user, entity_type="stage", entity_id=stage.id
    )
    await db.commit()
    return StageOut.model_validate(stage)


@router.put("/pipelines/{pipeline_id}/stage-order", response_model=PipelineOut)
async def reorder_stages(
    pipeline_id: uuid.UUID,
    data: StageOrderIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> PipelineOut:
    pipeline = await service.get_pipeline(db, pipeline_id)
    await service.reorder_stages(db, pipeline, data.stage_ids)
    await db.commit()
    return PipelineOut.model_validate(pipeline)


@router.patch("/stages/{stage_id}", response_model=StageOut, summary="Editar etapa")
async def update_stage(
    stage_id: uuid.UUID,
    data: StageUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> StageOut:
    stage = await service.update_stage(db, await service.get_stage(db, stage_id), data)
    await record_audit(
        db, action="stage.updated", actor=user, entity_type="stage", entity_id=stage.id
    )
    await db.commit()
    return StageOut.model_validate(stage)


@router.delete("/stages/{stage_id}", status_code=204, summary="Excluir etapa")
async def delete_stage(
    stage_id: uuid.UUID,
    move_to: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    stage = await service.get_stage(db, stage_id)
    await service.delete_stage(db, stage, move_to)
    await record_audit(
        db,
        action="stage.deleted",
        actor=user,
        entity_type="stage",
        entity_id=stage_id,
        changes={"name": stage.name, "moved_to": str(move_to) if move_to else None},
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
