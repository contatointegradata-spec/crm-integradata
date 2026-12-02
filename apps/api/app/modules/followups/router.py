"""Cadências (tela Follow-up) e o retorno do n8n (`/sent`, `/failed`)."""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.contacts.models import Contact
from app.modules.followups import service
from app.modules.followups.models import Cadence, FollowupMessage, FollowupRun
from app.modules.followups.schemas import (
    CadenceIn,
    CadenceOut,
    FailedIn,
    MessageOut,
    RunOut,
    SentIn,
    StartIn,
    StatsOut,
)
from app.modules.pipelines.models import Stage

router = APIRouter(prefix="/followups", tags=["followups"])


async def _cadence_out(db: AsyncSession, c: Cadence) -> CadenceOut:
    active = await db.scalar(
        select(func.count())
        .select_from(FollowupRun)
        .where(FollowupRun.cadence_id == c.id, FollowupRun.status.in_(("active", "waiting")))
    )
    return CadenceOut.model_validate(c).model_copy(update={"active_runs": int(active or 0)})


async def _apply(db: AsyncSession, c: Cadence, data: CadenceIn) -> None:
    if data.trigger_stage_id and await db.get(Stage, data.trigger_stage_id) is None:
        raise AppError(422, "invalid_stage", "Etapa não encontrada.")
    for key, value in data.model_dump().items():
        setattr(c, key, value)
    if data.trigger != "stage_entered":
        c.trigger_stage_id = None
    service.validate_cadence(c)


@router.get("/cadences", response_model=list[CadenceOut], summary="Listar cadências")
async def list_cadences(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[CadenceOut]:
    items = await service.list_cadences(db)
    await db.commit()  # a cadência padrão pode ter acabado de ser criada
    return [await _cadence_out(db, c) for c in items]


@router.post("/cadences", response_model=CadenceOut, status_code=201, summary="Criar cadência")
async def create_cadence(
    data: CadenceIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> CadenceOut:
    c = Cadence()
    await _apply(db, c, data)
    db.add(c)
    await db.flush()
    await record_audit(
        db, action="cadence.created", actor=user, entity_type="cadence", entity_id=c.id
    )
    await db.commit()
    return await _cadence_out(db, c)


@router.put("/cadences/{cadence_id}", response_model=CadenceOut, summary="Editar cadência")
async def update_cadence(
    cadence_id: uuid.UUID,
    data: CadenceIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> CadenceOut:
    c = await service.get_cadence(db, cadence_id)
    await _apply(db, c, data)
    await record_audit(
        db, action="cadence.updated", actor=user, entity_type="cadence", entity_id=c.id
    )
    await db.commit()
    return await _cadence_out(db, c)


@router.delete(
    "/cadences/{cadence_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir cadência"
)
async def delete_cadence(
    cadence_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    c = await service.get_cadence(db, cadence_id)
    await db.delete(c)
    await record_audit(
        db,
        action="cadence.deleted",
        actor=user,
        entity_type="cadence",
        entity_id=cadence_id,
        changes={"name": c.name},
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/stats", response_model=StatsOut, summary="Resumo da fila")
async def stats(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> StatsOut:
    rows = await db.execute(select(FollowupRun.status, func.count()).group_by(FollowupRun.status))
    counts: dict[str, int] = dict(rows.tuples().all())
    sent = await service.sent_today(db) - int(counts.get("waiting", 0))
    return StatsOut(
        active=int(counts.get("active", 0)),
        waiting=int(counts.get("waiting", 0)),
        sent_today=sent,
        daily_limit=service.daily_limit(),
    )


@router.get("/runs", response_model=list[RunOut], summary="Fila e histórico de follow-ups")
async def list_runs(
    status_: str | None = Query(default=None, alias="status"),
    contact_id: uuid.UUID | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[RunOut]:
    stmt = (
        select(FollowupRun, Cadence, Contact)
        .join(Cadence, Cadence.id == FollowupRun.cadence_id)
        .join(Contact, Contact.id == FollowupRun.contact_id)
    )
    if status_ == "pending":
        stmt = stmt.where(FollowupRun.status.in_(("active", "waiting"))).order_by(
            FollowupRun.next_at.asc().nulls_last()
        )
    else:
        if status_:
            stmt = stmt.where(FollowupRun.status == status_)
        stmt = stmt.order_by(FollowupRun.updated_at.desc())
    if contact_id:
        stmt = stmt.where(FollowupRun.contact_id == contact_id)
    rows = (await db.execute(stmt.limit(limit))).tuples()
    return [
        RunOut(
            id=r.id,
            cadence_id=c.id,
            cadence_name=c.name,
            contact_id=ct.id,
            contact_name=ct.name,
            opportunity_id=r.opportunity_id,
            step=min(r.step_index + 1, len(c.steps)),
            total_steps=len(c.steps),
            next_at=r.next_at,
            status=r.status,
            stop_reason=r.stop_reason,
            last_sent_at=r.last_sent_at,
            created_at=r.created_at,
        )
        for r, c, ct in rows
    ]


@router.post("/runs", status_code=201, summary="Colocar um contato numa cadência")
async def start_run(
    data: StartIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> dict[str, str]:
    c = await service.get_cadence(db, data.cadence_id)
    run = await service.start(db, c, data.contact_id, data.opportunity_id)
    if run is None:
        raise AppError(
            409,
            "not_started",
            "Não foi possível iniciar: o contato já está nesta cadência ou pediu para não receber.",
        )
    await record_audit(
        db, action="followup.started", actor=user, entity_type="followup", entity_id=run.id
    )
    await db.commit()
    return {"id": str(run.id)}


@router.post("/{run_id}/stop", summary="Cancelar o follow-up")
async def stop_run(
    run_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> dict[str, str]:
    run = await service.get_run(db, run_id)
    if run.status in ("active", "waiting"):
        run.status, run.stop_reason, run.next_at = "stopped", f"cancelado por {user.name}", None
        await record_audit(
            db, action="followup.stopped", actor=user, entity_type="followup", entity_id=run.id
        )
        await db.commit()
    return {"status": run.status}


@router.get("/{run_id}/messages", response_model=list[MessageOut], summary="Envios do follow-up")
async def messages(
    run_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[MessageOut]:
    rows = (
        await db.execute(
            select(FollowupMessage)
            .where(FollowupMessage.run_id == run_id)
            .order_by(FollowupMessage.created_at)
        )
    ).scalars()
    return [MessageOut.model_validate(m) for m in rows]


@router.post("/{run_id}/sent", summary="n8n: mensagem enviada")
async def sent(
    run_id: uuid.UUID,
    data: SentIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, object]:
    run = await service.mark_sent(db, await service.get_run(db, run_id), data.text)
    await db.commit()
    return {"status": run.status, "next_at": run.next_at.isoformat() if run.next_at else None}


@router.post("/{run_id}/failed", summary="n8n: envio falhou")
async def failed(
    run_id: uuid.UUID,
    data: FailedIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, object]:
    run = await service.mark_failed(db, await service.get_run(db, run_id), data.error)
    await db.commit()
    return {"status": run.status}
