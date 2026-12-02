"""Cadências de follow-up e remarketing.

Como funciona (ADR-042):
1. Um gatilho inicia uma "corrida" (`FollowupRun`) para o contato: lead qualificado no WhatsApp,
   oportunidade entrou numa etapa, ou o job diário de remarketing (perdidos/sem conversa há N dias).
2. O job `followups_due` (worker, a cada minuto) pega os passos vencidos dentro do horário
   comercial e emite o evento `followup.due` (webhook assinado) para o n8n.
3. O n8n escreve a mensagem com IA, envia pela Evolution e confirma em `/followups/{id}/sent`
   (ou `/failed`). O CRM grava na timeline e agenda o próximo passo.
4. A corrida para sozinha quando o lead responde, agenda reunião, a oportunidade é ganha/perdida
   ou o contato pediu para não receber (opt-out).
"""

import uuid
from datetime import UTC, datetime, time, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_tz, today_local
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.activities.models import Activity
from app.modules.activities.service import log_system_event
from app.modules.contacts.models import Contact
from app.modules.followups.models import Cadence, FollowupMessage, FollowupRun
from app.modules.opportunities.models import Opportunity
from app.modules.webhooks.service import contact_data, emit_event

DEFAULT_CADENCE = {
    "name": "Lead qualificado (padrão)",
    "trigger": "lead.qualified",
    "steps": [
        {
            "delay_hours": 2,
            "objective": "Agradecer o contato, retomar o interesse e oferecer uma "
            "conversa rápida (reunião de 20 minutos).",
        },
        {
            "delay_hours": 48,
            "objective": "Tirar dúvidas que possam ter ficado e sugerir dois "
            "horários para a reunião.",
        },
        {
            "delay_hours": 120,
            "objective": "Última tentativa, educada: perguntar se ainda faz "
            "sentido conversar e deixar a porta aberta.",
        },
    ],
}
WAIT_CONFIRMATION = timedelta(hours=2)  # sem resposta do n8n: tenta de novo
MAX_ATTEMPTS = 3


def daily_limit() -> int:
    return get_settings().followup_daily_limit


# --- Horário comercial ----------------------------------------------------------------------


def next_business_time(when: datetime, cadence: Cadence) -> datetime:
    """Primeiro instante >= `when` dentro do horário comercial da cadência."""
    if not cadence.business_hours:
        return when
    tz = business_tz()
    local = when.astimezone(tz)
    days = set(cadence.weekdays or [0, 1, 2, 3, 4])
    for _ in range(14):
        start = datetime.combine(local.date(), time(cadence.start_hour), tzinfo=tz)
        end = datetime.combine(local.date(), time(cadence.end_hour), tzinfo=tz)
        if local.weekday() in days and local < end:
            return max(local, start).astimezone(UTC)
        local = datetime.combine(local.date() + timedelta(days=1), time(0), tzinfo=tz)
    return when


def in_business_hours(now: datetime, cadence: Cadence) -> bool:
    return next_business_time(now, cadence) <= now


# --- Cadências --------------------------------------------------------------------------------


async def ensure_default(db: AsyncSession) -> None:
    if not await db.scalar(select(func.count()).select_from(Cadence)):
        db.add(Cadence(**DEFAULT_CADENCE, is_active=True))
        await db.flush()


async def list_cadences(db: AsyncSession) -> list[Cadence]:
    await ensure_default(db)
    return list((await db.execute(select(Cadence).order_by(Cadence.created_at))).scalars())


async def get_cadence(db: AsyncSession, cadence_id: uuid.UUID) -> Cadence:
    found = await db.get(Cadence, cadence_id)
    if found is None:
        raise AppError(404, "not_found", "Cadência não encontrada.")
    return found


def validate_cadence(c: Cadence) -> None:
    if not c.steps:
        raise AppError(422, "no_steps", "Inclua pelo menos um passo.")
    if c.trigger == "stage_entered" and not c.trigger_stage_id:
        raise AppError(422, "stage_required", "Escolha a etapa que inicia a cadência.")
    if c.trigger.startswith("remarketing") and not c.remarketing_days:
        raise AppError(422, "days_required", "Informe depois de quantos dias.")
    if not 0 <= c.start_hour < c.end_hour <= 24:
        raise AppError(422, "invalid_hours", "Horário comercial inválido.")


# --- Iniciar / parar ------------------------------------------------------------------------


async def _active_run(
    db: AsyncSession, cadence_id: uuid.UUID, contact_id: uuid.UUID
) -> FollowupRun | None:
    return await db.scalar(
        select(FollowupRun).where(
            FollowupRun.cadence_id == cadence_id,
            FollowupRun.contact_id == contact_id,
            FollowupRun.status.in_(("active", "waiting")),
        )
    )


async def start(
    db: AsyncSession,
    cadence: Cadence,
    contact_id: uuid.UUID,
    opportunity_id: uuid.UUID | None,
) -> FollowupRun | None:
    contact = await db.get(Contact, contact_id)
    if contact is None or contact.deleted_at is not None or contact.consent_status == "opt_out":
        return None
    if await _active_run(db, cadence.id, contact_id):
        return None
    first = cadence.steps[0]
    when = datetime.now(UTC) + timedelta(hours=float(first.get("delay_hours") or 0))
    run = FollowupRun(
        cadence_id=cadence.id,
        contact_id=contact_id,
        opportunity_id=opportunity_id,
        step_index=0,
        next_at=next_business_time(when, cadence),
        status="active",
        attempts=0,
    )
    db.add(run)
    await db.flush()
    return run


async def start_for_trigger(
    db: AsyncSession,
    trigger: str,
    contact_id: uuid.UUID,
    opportunity_id: uuid.UUID | None,
    *,
    stage_id: uuid.UUID | None = None,
) -> int:
    await ensure_default(db)
    stmt = select(Cadence).where(Cadence.trigger == trigger, Cadence.is_active.is_(True))
    if stage_id is not None:
        stmt = stmt.where(Cadence.trigger_stage_id == stage_id)
    started = 0
    for cadence in (await db.execute(stmt)).scalars():
        if await start(db, cadence, contact_id, opportunity_id):
            started += 1
    return started


async def stop_for_contact(db: AsyncSession, contact_id: uuid.UUID, reason: str) -> int:
    runs = list(
        (
            await db.execute(
                select(FollowupRun).where(
                    FollowupRun.contact_id == contact_id,
                    FollowupRun.status.in_(("active", "waiting")),
                )
            )
        ).scalars()
    )
    for run in runs:
        run.status, run.stop_reason, run.next_at = "stopped", reason, None
    if runs:
        await db.flush()
    return len(runs)


async def on_stage_changed(db: AsyncSession, data: dict[str, Any]) -> None:
    """Chamado pelo emit_event: para o follow-up em reunião/ganho/perdido e inicia cadências de
    "entrou na etapa"."""
    stage = data.get("stage") or {}
    contact = data.get("contact") or {}
    contact_id = contact.get("id")
    if not contact_id:
        return
    cid = uuid.UUID(str(contact_id))
    name = str(stage.get("name") or "").casefold()
    if stage.get("kind") in ("won", "lost") or "reuni" in name:
        await stop_for_contact(db, cid, f"etapa: {stage.get('name')}")
    if stage.get("id"):
        await start_for_trigger(
            db,
            "stage_entered",
            cid,
            uuid.UUID(str(data["id"])) if data.get("id") else None,
            stage_id=uuid.UUID(str(stage["id"])),
        )


# --- Envio (worker) ---------------------------------------------------------------------------


async def sent_today(db: AsyncSession) -> int:
    tz = business_tz()
    start_day = datetime.combine(today_local(), time(0), tzinfo=tz)
    sent = await db.scalar(
        select(func.count())
        .select_from(FollowupMessage)
        .where(FollowupMessage.status == "sent", FollowupMessage.created_at >= start_day)
    )
    waiting = await db.scalar(
        select(func.count()).select_from(FollowupRun).where(FollowupRun.status == "waiting")
    )
    return int(sent or 0) + int(waiting or 0)


async def _recent_history(db: AsyncSession, contact_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(Activity)
            .where(Activity.contact_id == contact_id, Activity.kind == "whatsapp")
            .order_by(Activity.occurred_at.desc())
            .limit(8)
        )
    ).scalars()
    return [
        {
            "direction": (a.meta or {}).get("direction"),
            "text": (a.body or "")[:600],
            "at": a.occurred_at.isoformat(),
        }
        for a in reversed(list(rows))
    ]


async def dispatch_due(db: AsyncSession, *, now: datetime | None = None) -> dict[str, int]:
    """Emite `followup.due` para os passos vencidos (respeitando horário e limite diário)."""
    now = now or datetime.now(UTC)
    counts = {"dispatched": 0, "deferred": 0, "retried": 0, "stopped": 0}

    # Confirmações que não chegaram: tenta de novo algumas vezes.
    for run in (
        await db.execute(
            select(FollowupRun).where(
                FollowupRun.status == "waiting",
                FollowupRun.dispatched_at <= now - WAIT_CONFIRMATION,
            )
        )
    ).scalars():
        if run.attempts >= MAX_ATTEMPTS:
            run.status, run.stop_reason = "stopped", "n8n não confirmou o envio"
            counts["stopped"] += 1
        else:
            run.status, run.next_at = "active", now
            counts["retried"] += 1

    budget = daily_limit() - await sent_today(db)
    due = (
        await db.execute(
            select(FollowupRun)
            .where(FollowupRun.status == "active", FollowupRun.next_at <= now)
            .order_by(FollowupRun.next_at)
            .limit(100)
            .with_for_update(skip_locked=True)
        )
    ).scalars()
    for run in list(due):
        cadence = await db.get(Cadence, run.cadence_id)
        contact = await db.get(Contact, run.contact_id)
        if cadence is None or contact is None or contact.deleted_at is not None:
            run.status, run.stop_reason = "stopped", "contato ou cadência removidos"
            counts["stopped"] += 1
            continue
        if contact.consent_status == "opt_out":
            run.status, run.stop_reason = "stopped", "opt-out"
            counts["stopped"] += 1
            continue
        if not cadence.is_active:
            continue
        if not in_business_hours(now, cadence):
            run.next_at = next_business_time(now, cadence)
            counts["deferred"] += 1
            continue
        if budget <= 0:
            counts["deferred"] += 1
            continue  # limite do dia: fica para amanhã (sem mudar next_at)
        step = cadence.steps[run.step_index]
        opp = await db.get(Opportunity, run.opportunity_id) if run.opportunity_id else None
        await emit_event(
            db,
            "followup.due",
            {
                "followup_id": run.id,
                "step": run.step_index + 1,
                "total_steps": len(cadence.steps),
                "objective": step.get("objective"),
                "cadence": cadence.name,
                "contact": await contact_data(db, contact),
                "interest": ", ".join(opp.products) if opp and opp.products else None,
                "history": await _recent_history(db, contact.id),
            },
        )
        run.status, run.dispatched_at = "waiting", now
        run.attempts += 1
        budget -= 1
        counts["dispatched"] += 1
    await db.flush()
    return counts


async def get_run(db: AsyncSession, run_id: uuid.UUID) -> FollowupRun:
    run = await db.get(FollowupRun, run_id)
    if run is None:
        raise AppError(404, "not_found", "Follow-up não encontrado.")
    return run


async def mark_sent(db: AsyncSession, run: FollowupRun, text: str) -> FollowupRun:
    if run.status not in ("waiting", "active"):
        raise AppError(409, "not_pending", "Este follow-up não está aguardando envio.")
    cadence = await db.get(Cadence, run.cadence_id)
    if cadence is None:
        raise AppError(409, "no_cadence", "Cadência removida.")
    now = datetime.now(UTC)
    step = cadence.steps[run.step_index]
    db.add(
        FollowupMessage(
            run_id=run.id,
            step_index=run.step_index,
            objective=step.get("objective"),
            text=text,
            status="sent",
        )
    )
    await log_system_event(
        db,
        f"Follow-up enviado ({run.step_index + 1}/{len(cadence.steps)}): {cadence.name}",
        kind="whatsapp",
        contact_id=run.contact_id,
        opportunity_id=run.opportunity_id,
        body=text[:5000],
        meta={"direction": "out", "sender": "followup", "run_id": str(run.id)},
    )
    contact = await db.get(Contact, run.contact_id)
    if contact is not None:
        contact.last_activity_at = now
    run.last_sent_at, run.attempts, run.dispatched_at = now, 0, None
    run.step_index += 1
    if run.step_index >= len(cadence.steps):
        run.status, run.next_at, run.stop_reason = "done", None, "cadência concluída"
    else:
        delay = float(cadence.steps[run.step_index].get("delay_hours") or 0)
        run.status = "active"
        run.next_at = next_business_time(now + timedelta(hours=delay), cadence)
    await db.flush()
    return run


async def mark_failed(db: AsyncSession, run: FollowupRun, error: str) -> FollowupRun:
    db.add(
        FollowupMessage(
            run_id=run.id, step_index=run.step_index, status="failed", error=error[:2000]
        )
    )
    if run.attempts >= MAX_ATTEMPTS:
        run.status, run.stop_reason, run.next_at = "stopped", f"falhou: {error[:80]}", None
    else:
        run.status, run.next_at = "active", datetime.now(UTC) + timedelta(hours=1)
    await db.flush()
    return run


# --- Remarketing (job diário) ----------------------------------------------------------------


async def scan_remarketing(db: AsyncSession) -> dict[str, int]:
    """Cria corridas para quem se encaixa nas cadências de remarketing (uma vez a cada 60 dias)."""
    now = datetime.now(UTC)
    counts = {"remarketing_lost": 0, "remarketing_silent": 0}
    cadences = list(
        (
            await db.execute(
                select(Cadence).where(
                    Cadence.is_active.is_(True),
                    Cadence.trigger.in_(("remarketing_lost", "remarketing_silent")),
                )
            )
        ).scalars()
    )
    for cadence in cadences:
        days = int(cadence.remarketing_days or 30)
        threshold = now - timedelta(days=days)
        window = threshold - timedelta(days=1)  # só quem cruzou o limite no último dia
        if cadence.trigger == "remarketing_lost":
            rows = (
                await db.execute(
                    select(Opportunity.contact_id, Opportunity.id).where(
                        Opportunity.status == "lost",
                        Opportunity.deleted_at.is_(None),
                        Opportunity.contact_id.is_not(None),
                        Opportunity.closed_at <= threshold,
                        Opportunity.closed_at > window,
                    )
                )
            ).tuples()
        else:
            rows = (
                await db.execute(
                    select(Opportunity.contact_id, Opportunity.id)
                    .join(Contact, Contact.id == Opportunity.contact_id)
                    .where(
                        Opportunity.status == "open",
                        Opportunity.deleted_at.is_(None),
                        Contact.last_activity_at <= threshold,
                        Contact.last_activity_at > window,
                    )
                )
            ).tuples()
        for contact_id, opp_id in rows:
            if contact_id is None:
                continue
            recent = await db.scalar(
                select(FollowupRun.id).where(
                    FollowupRun.cadence_id == cadence.id,
                    FollowupRun.contact_id == contact_id,
                    FollowupRun.created_at >= now - timedelta(days=60),
                )
            )
            if recent:
                continue
            if await start(db, cadence, contact_id, opp_id):
                counts[cadence.trigger] += 1
    return counts
