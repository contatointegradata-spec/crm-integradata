import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.tasks import service
from app.modules.tasks.schemas import (
    DueFilter,
    TaskCompleteOut,
    TaskIn,
    TaskKind,
    TaskOut,
    TaskStatus,
    TaskUpdate,
)

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=list[TaskOut], summary="Listar tarefas")
async def list_tasks(
    status_: TaskStatus | None = Query(default="open", alias="status"),
    due: DueFilter | None = None,
    assignee_id: uuid.UUID | None = None,
    contact_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    opportunity_id: uuid.UUID | None = None,
    contract_id: uuid.UUID | None = None,
    kind: TaskKind | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[TaskOut]:
    filters = service.TaskFilters(
        status=status_,
        due=due,
        assignee_id=assignee_id,
        contact_id=contact_id,
        company_id=company_id,
        opportunity_id=opportunity_id,
        contract_id=contract_id,
        kind=kind,
    )
    return [service.to_out(t) for t in await service.list_tasks(db, filters, limit)]


@router.post("", response_model=TaskOut, status_code=201, summary="Criar tarefa")
async def create_task(
    data: TaskIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> TaskOut:
    task = await service.create_task(db, data, user)
    await record_audit(db, action="task.created", actor=user, entity_type="task", entity_id=task.id)
    await db.commit()
    return service.to_out(task)


@router.get("/{task_id}", response_model=TaskOut, summary="Detalhe da tarefa")
async def get_task(
    task_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> TaskOut:
    return service.to_out(await service.get_task(db, task_id))


@router.patch("/{task_id}", response_model=TaskOut, summary="Editar tarefa")
async def update_task(
    task_id: uuid.UUID,
    data: TaskUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TaskOut:
    task = await service.get_task(db, task_id)
    changes, _next = await service.update_task(db, task, data, user)
    if changes:
        await record_audit(
            db,
            action="task.updated",
            actor=user,
            entity_type="task",
            entity_id=task.id,
            changes=changes,
        )
    await db.commit()
    return service.to_out(task)


@router.post("/{task_id}/complete", response_model=TaskCompleteOut, summary="Concluir")
async def complete_task(
    task_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> TaskCompleteOut:
    task = await service.get_task(db, task_id)
    next_task = await service.complete_task(db, task, user)
    await record_audit(
        db, action="task.completed", actor=user, entity_type="task", entity_id=task.id
    )
    await db.commit()
    return TaskCompleteOut(
        task=service.to_out(task), next_task=service.to_out(next_task) if next_task else None
    )


@router.post("/{task_id}/reopen", response_model=TaskOut, summary="Reabrir")
async def reopen_task(
    task_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> TaskOut:
    task = await service.get_task(db, task_id)
    await service.reopen_task(db, task)
    await record_audit(
        db, action="task.reopened", actor=user, entity_type="task", entity_id=task.id
    )
    await db.commit()
    return service.to_out(task)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir tarefa")
async def delete_task(
    task_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> Response:
    from datetime import UTC, datetime

    task = await service.get_task(db, task_id)
    task.deleted_at = datetime.now(UTC)
    await record_audit(db, action="task.deleted", actor=user, entity_type="task", entity_id=task.id)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{task_id}/restore", response_model=TaskOut, summary="Desfazer exclusão")
async def restore_task(
    task_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> TaskOut:
    from app.core.errors import AppError
    from app.modules.tasks.models import Task

    task = await db.get(Task, task_id)
    if not task:
        raise AppError(404, "not_found", "Tarefa não encontrada.")
    task.deleted_at = None
    await record_audit(
        db, action="task.restored", actor=user, entity_type="task", entity_id=task.id
    )
    await db.commit()
    return service.to_out(task)
