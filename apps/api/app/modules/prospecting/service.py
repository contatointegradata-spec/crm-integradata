"""Regras da prospecção por nicho (ver o docstring de `models.py`).

Pontos de atenção:
- A fila é a proteção contra disparo em massa: marcar 300 empresas de uma vez só cria 300
  itens `queued`; o job libera um por vez, no ritmo configurado.
- Modo teste: tudo vai para o número do dono, fora da janela de horário e com 1 minuto de
  intervalo. Nada é criado no funil (só um registro na timeline da empresa).
- O n8n pode repetir uma confirmação (retentativa de rede): `sent`/`skipped`/`failed` são
  idempotentes, um item já finalizado não muda mais.
"""

import random
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import text
from app.core.clock import business_tz, now_local
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.automations.models import Automation
from app.modules.companies.models import Company
from app.modules.contacts import service as contacts_service
from app.modules.contacts.models import Contact
from app.modules.contacts.schemas import ContactIn, PhoneIn
from app.modules.opportunities import service as opp_service
from app.modules.opportunities.schemas import OpportunityIn
from app.modules.prospecting.models import (
    BLOCKING_STATUSES,
    Niche,
    ProspectItem,
    ProspectSettings,
)
from app.modules.prospecting.schemas import NicheIn, NicheUpdate, SettingsIn
from app.modules.tags.models import Tag
from app.modules.webhooks.models import WebhookEndpoint

EVENT = "prospect.due"
TRIGGER = "company.tagged"
ACTION = "prospect_whatsapp"
SOURCE = "Prospecção"
# Sem confirmação do n8n depois disso, o item volta para a fila (até MAX_ATTEMPTS vezes).
REDISPATCH_AFTER = timedelta(hours=2)
MAX_ATTEMPTS = 3
TEST_GAP_S = 60


def _aware(value: datetime | None) -> datetime | None:
    """O SQLite dos testes devolve datas sem fuso; o Postgres, com fuso. Normaliza para UTC."""
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=UTC)


# --- Configurações ------------------------------------------------------------------------


async def get_settings_row(db: AsyncSession) -> ProspectSettings:
    row = await db.scalar(select(ProspectSettings).limit(1))
    if row is None:
        # Nasce em modo teste e pausada: nada sai até o dono informar o número de teste.
        row = ProspectSettings(
            test_mode=True,
            paused=True,
            daily_limit=30,
            start_hour=9,
            end_hour=17,
            weekdays_only=True,
            min_gap_minutes=5,
            max_gap_minutes=10,
        )
        db.add(row)
        await db.flush()
    return row


async def save_settings(db: AsyncSession, data: SettingsIn) -> ProspectSettings:
    row = await get_settings_row(db)
    for key, value in data.model_dump().items():
        setattr(row, key, value)
    await db.flush()
    return row


async def has_endpoint(db: AsyncSession) -> bool:
    endpoints = (
        await db.execute(select(WebhookEndpoint.events).where(WebhookEndpoint.is_active.is_(True)))
    ).scalars()
    return any(EVENT in (events or []) for events in endpoints)


def _day_start_utc() -> datetime:
    local = now_local().replace(hour=0, minute=0, second=0, microsecond=0)
    return local.astimezone(UTC)


async def sent_today(db: AsyncSession) -> int:
    """Envios que contam no limite diário (liberados hoje e não pulados/falhos)."""
    return int(
        await db.scalar(
            select(func.count(ProspectItem.id)).where(
                ProspectItem.dispatched_at >= _day_start_utc(),
                ProspectItem.status.in_(("dispatched", "sent", "test")),
            )
        )
        or 0
    )


async def queued_count(db: AsyncSession) -> int:
    return int(
        await db.scalar(select(func.count(ProspectItem.id)).where(ProspectItem.status == "queued"))
        or 0
    )


# --- Nichos -------------------------------------------------------------------------------


async def list_niches(db: AsyncSession) -> list[Niche]:
    return list((await db.execute(select(Niche).order_by(Niche.name))).scalars())


async def get_niche(db: AsyncSession, niche_id: uuid.UUID) -> Niche:
    niche = await db.get(Niche, niche_id)
    if niche is None:
        raise AppError(404, "not_found", "Nicho não encontrado.")
    return niche


async def niche_counts(db: AsyncSession) -> dict[uuid.UUID, dict[str, int]]:
    rows = await db.execute(
        select(ProspectItem.niche_id, ProspectItem.status, func.count(ProspectItem.id)).group_by(
            ProspectItem.niche_id, ProspectItem.status
        )
    )
    out: dict[uuid.UUID, dict[str, int]] = {}
    for niche_id, status, n in rows:
        out.setdefault(niche_id, {})[status] = int(n)
    return out


def _automation_values(niche: Niche, tag: Tag) -> dict[str, Any]:
    return {
        "name": f"Prospecção · {tag.name}"[:100],
        "trigger": TRIGGER,
        "conditions": [{"field": "tag.name", "op": "equals", "value": tag.name}],
        "actions": [{"type": ACTION, "params": {"niche_id": str(niche.id)}}],
        "is_active": niche.is_active,
    }


async def _sync_automation(db: AsyncSession, niche: Niche) -> None:
    """Cria ou atualiza a automação "Prospecção · <tag>" do nicho."""
    tag = await db.get(Tag, niche.tag_id)
    if tag is None:
        return
    values = _automation_values(niche, tag)
    automation = await db.get(Automation, niche.automation_id) if niche.automation_id else None
    if automation is None:
        automation = Automation(**values, runs_count=0)
        db.add(automation)
        await db.flush()
        niche.automation_id = automation.id
    else:
        for key, value in values.items():
            setattr(automation, key, value)
    await db.flush()


async def create_niche(db: AsyncSession, data: NicheIn) -> Niche:
    tag = await db.get(Tag, data.tag_id)
    if tag is None:
        raise AppError(422, "invalid_tag", "Tag não encontrada.")
    if await db.scalar(select(Niche.id).where(Niche.tag_id == tag.id)):
        raise AppError(409, "niche_exists", f"Já existe um nicho para a tag {tag.name}.")
    values = data.model_dump(exclude={"is_active"})
    niche = Niche(**values, is_active=data.is_active if data.is_active is not None else True)
    db.add(niche)
    await db.flush()
    await _sync_automation(db, niche)
    return niche


async def update_niche(db: AsyncSession, niche: Niche, data: NicheUpdate) -> None:
    values = data.model_dump(exclude_unset=True)
    for key in ("name", "is_active"):
        if key in values and values[key] is None:
            values.pop(key)
    for key, value in values.items():
        setattr(niche, key, value)
    await db.flush()
    await _sync_automation(db, niche)


async def delete_niche(db: AsyncSession, niche: Niche) -> None:
    if niche.automation_id:
        automation = await db.get(Automation, niche.automation_id)
        if automation is not None:
            await db.delete(automation)
    await db.delete(niche)  # a fila do nicho vai junto (ON DELETE CASCADE)
    await db.flush()


def playbook(niche: Niche, tag_name: str | None = None) -> dict[str, Any]:
    """O que a IA precisa saber do nicho (vai no evento e no resumo do lead)."""
    return {
        "id": str(niche.id),
        "name": niche.name,
        "tag": tag_name,
        "pains": niche.pains,
        "offer": niche.offer,
        "tone": niche.tone,
        "instructions": niche.instructions,
    }


# --- Fila ---------------------------------------------------------------------------------


async def _contact_by_phone(db: AsyncSession, phone: str) -> Contact | None:
    from app.modules.conversations.service import find_contact

    try:
        return await find_contact(db, phone)
    except AppError:
        return None


async def enqueue_company(
    db: AsyncSession, company_id: uuid.UUID, niche_id: uuid.UUID
) -> tuple[str, str]:
    """Põe a empresa na fila do nicho.

    Devolve (código, texto): código queued | skipped | already | invalid; o texto vai para o
    histórico da automação.
    """
    niche = await db.get(Niche, niche_id)
    if niche is None:
        return "invalid", "nicho não existe mais"
    if not niche.is_active:
        return "invalid", f"nicho {niche.name} desativado"
    company = await db.get(Company, company_id)
    if company is None or company.deleted_at is not None:
        return "invalid", "empresa não encontrada"
    blocking = await db.scalar(
        select(ProspectItem.status).where(
            ProspectItem.company_id == company.id,
            ProspectItem.niche_id == niche.id,
            ProspectItem.status.in_(BLOCKING_STATUSES),
        )
    )
    if blocking:
        return "already", f"{company.name} já está na prospecção ({blocking})"

    item = ProspectItem(company_id=company.id, niche_id=niche.id, status="queued", attempts=0)
    # Motivos para não abordar, resolvidos já na entrada (ficam visíveis na fila).
    if not company.phone:
        item.status, item.reason = "skipped", "empresa sem telefone"
    else:
        contact = await _contact_by_phone(db, company.phone)
        if contact is not None and contact.consent_status == "opt_out":
            item.status, item.reason = "skipped", "contato pediu para não receber mensagens"
        elif contact is not None:
            from app.modules.conversations.service import open_opportunity

            if await open_opportunity(db, contact) is not None:
                item.status, item.reason = "skipped", "já está em conversa no funil"
    db.add(item)
    await db.flush()
    if item.status == "skipped":
        return "skipped", f"{company.name}: {item.reason}"
    return "queued", f"{company.name} entrou na fila de {niche.name}"


async def enqueue_many(
    db: AsyncSession, company_ids: list[uuid.UUID], niche_id: uuid.UUID
) -> dict[str, int]:
    """Enfileirar pela tela (sem depender de tag)."""
    await get_niche(db, niche_id)
    counts = {"queued": 0, "skipped": 0, "already": 0}
    for company_id in dict.fromkeys(company_ids):  # sem repetidos, na ordem
        code, _ = await enqueue_company(db, company_id, niche_id)
        counts["already" if code == "invalid" else code] += 1
    return counts


async def get_item(db: AsyncSession, item_id: uuid.UUID) -> ProspectItem:
    item = await db.get(ProspectItem, item_id)
    if item is None:
        raise AppError(404, "not_found", "Item da fila não encontrado.")
    return item


async def cancel(db: AsyncSession, item: ProspectItem) -> None:
    if item.status not in ("queued", "dispatched"):
        raise AppError(409, "not_cancellable", "Só dá para cancelar itens que ainda não saíram.")
    item.status, item.reason = "cancelled", "cancelado na tela"
    await db.flush()


async def cancel_all_queued(db: AsyncSession, niche_id: uuid.UUID | None) -> int:
    stmt = select(ProspectItem).where(ProspectItem.status == "queued")
    if niche_id:
        stmt = stmt.where(ProspectItem.niche_id == niche_id)
    items = list((await db.execute(stmt)).scalars())
    for item in items:
        item.status, item.reason = "cancelled", "cancelado na tela"
    await db.flush()
    return len(items)


# --- Liberação (job do worker) -------------------------------------------------------------


def _in_window(cfg: ProspectSettings, now: datetime) -> bool:
    local = now.astimezone(business_tz())
    if cfg.weekdays_only and local.weekday() >= 5:
        return False
    return cfg.start_hour <= local.hour < cfg.end_hour


async def _recover_stale(db: AsyncSession, now: datetime) -> None:
    """Itens liberados há muito tempo sem resposta do n8n voltam para a fila (ou falham)."""
    stale = (
        await db.execute(
            select(ProspectItem).where(
                ProspectItem.status == "dispatched",
                ProspectItem.dispatched_at < now - REDISPATCH_AFTER,
            )
        )
    ).scalars()
    for item in stale:
        if item.attempts >= MAX_ATTEMPTS:
            item.status, item.reason = "failed", "o n8n não confirmou o envio"
        else:
            item.status = "queued"


def _api_url(path: str) -> str:
    return get_settings().public_url.rstrip("/") + "/api/v1" + path


async def event_data(db: AsyncSession, item: ProspectItem, company: Company) -> dict[str, Any]:
    niche = await db.get(Niche, item.niche_id)
    tag = await db.get(Tag, niche.tag_id) if niche else None
    base = get_settings().public_url.rstrip("/")
    return {
        "item_id": str(item.id),
        "test_mode": item.test_mode,
        "send_to": item.phone,
        "attempt": item.attempts,
        "company": {
            "id": str(company.id),
            "name": company.name,
            "phone": company.phone,
            "segment": company.segment,
            "city": company.city,
            "state": company.state,
            "website": company.website,
            "instagram": company.instagram,
            # Texto, não número: o n8n confere o HMAC com JSON.stringify, que escreve 5.0 como
            # "5" (o Python escreve "5.0") e a assinatura não bateria.
            "rating": f"{company.rating:.1f}" if company.rating is not None else None,
            "reviews_count": company.reviews_count,
            "notes": company.notes,
            "tags": [t.name for t in company.tags],
            "url": f"{base}/empresas/{company.id}",
        },
        "niche": playbook(niche, tag.name if tag else None) if niche else None,
        "callbacks": {
            "sent": _api_url(f"/prospecting/items/{item.id}/sent"),
            "skipped": _api_url(f"/prospecting/items/{item.id}/skipped"),
            "failed": _api_url(f"/prospecting/items/{item.id}/failed"),
        },
    }


async def dispatch_due(db: AsyncSession, now: datetime | None = None) -> dict[str, Any]:
    """Libera no máximo UM item da fila, se o ritmo permitir. Chamado a cada minuto."""
    from app.modules.webhooks.service import emit_event

    now = now or datetime.now(UTC)
    await _recover_stale(db, now)
    cfg = await get_settings_row(db)
    if cfg.paused:
        return {"status": "paused"}
    if cfg.test_mode and not cfg.test_phone:
        return {"status": "no_test_phone"}
    if not await has_endpoint(db):
        return {"status": "no_endpoint"}  # sem destino, o evento não chegaria ao n8n
    if not cfg.test_mode and not _in_window(cfg, now):
        return {"status": "outside_window"}
    if await sent_today(db) >= cfg.daily_limit:
        return {"status": "daily_limit"}

    last = await db.scalar(
        select(ProspectItem)
        .where(
            ProspectItem.dispatched_at.is_not(None),
            ProspectItem.status.in_(("dispatched", "sent", "test")),
        )
        .order_by(ProspectItem.dispatched_at.desc())
        .limit(1)
    )
    last_at = _aware(last.dispatched_at) if last else None
    if last is not None and last_at is not None:
        gap = TEST_GAP_S if cfg.test_mode else last.gap_s
        if now < last_at + timedelta(seconds=gap):
            return {"status": "waiting"}

    item = await db.scalar(
        select(ProspectItem)
        .where(ProspectItem.status == "queued")
        .order_by(ProspectItem.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if item is None:
        return {"status": "empty"}
    company = await db.get(Company, item.company_id)
    niche = await db.get(Niche, item.niche_id)
    if company is None or company.deleted_at is not None or not company.phone:
        item.status, item.reason = "skipped", "empresa excluída ou sem telefone"
        await db.flush()
        return {"status": "skipped"}
    if niche is None or not niche.is_active:
        item.status, item.reason = "cancelled", "nicho desativado"
        await db.flush()
        return {"status": "skipped"}

    item.test_mode = cfg.test_mode
    item.phone = cfg.test_phone if cfg.test_mode else company.phone
    item.status = "dispatched"
    item.dispatched_at = now
    item.attempts += 1
    lo, hi = cfg.min_gap_minutes * 60, cfg.max_gap_minutes * 60
    item.gap_s = random.randint(lo, max(lo, hi))  # noqa: S311 (não é criptografia)
    item.reason = None
    await db.flush()
    await emit_event(db, EVENT, await event_data(db, item, company))
    return {"status": "dispatched", "item_id": str(item.id), "test_mode": cfg.test_mode}


# --- Confirmações do n8n ------------------------------------------------------------------

FINAL = ("sent", "test", "skipped", "failed", "cancelled")


async def _ensure_contact(db: AsyncSession, company: Company, phone: str, actor: User) -> Contact:
    """Contato da empresa com o número abordado (criado se não existir)."""
    contact = await _contact_by_phone(db, phone)
    if contact is not None:
        if contact.company_id is None:
            contact.company_id = company.id
        return contact
    from app.modules.conversations.service import canonical

    number = canonical(phone)
    return await contacts_service.create_contact(
        db,
        ContactIn(
            name=company.name,
            status="lead",
            source=SOURCE,
            company_id=company.id,
            city=company.city,
            state=company.state,
            owner_id=company.owner_id or actor.id,
            phones=[PhoneIn(phone=number, is_whatsapp=True, is_primary=True)],
        ),
        actor,
        allow_duplicate=True,
    )


async def mark_sent(
    db: AsyncSession, item: ProspectItem, body: str, phone: str | None, actor: User
) -> ProspectItem:
    if item.status in FINAL:
        return item  # confirmação repetida
    company = await db.get(Company, item.company_id)
    niche = await db.get(Niche, item.niche_id)
    now = datetime.now(UTC)
    item.message = body
    item.sent_at = now
    if phone and text.normalize_phone(phone):
        item.phone = text.normalize_phone(phone)
    if item.test_mode or company is None:
        item.status = "test" if item.test_mode else "sent"
        if company is not None:
            await log_system_event(
                db,
                "Teste de prospecção enviado ao número de teste",
                company_id=company.id,
                body=body[:5000],
                meta={"niche": niche.name if niche else None, "item_id": str(item.id)},
            )
        await db.flush()
        return item

    from app.modules.conversations import funnel
    from app.modules.conversations.service import open_opportunity

    contact = await _ensure_contact(db, company, item.phone or company.phone or "", actor)
    item.contact_id = contact.id
    item.status = "sent"
    opp = await open_opportunity(db, contact)
    if opp is None:
        stage = await funnel.stage(db, funnel.NEW)
        title = f"{company.name} · {niche.name}" if niche else company.name
        opp = await opp_service.create_opportunity(
            db,
            OpportunityIn(
                title=title[:200],
                contact_id=contact.id,
                company_id=company.id,
                owner_id=company.owner_id or actor.id,
                pipeline_id=stage.pipeline_id,
                stage_id=stage.id,
                source=SOURCE,
                products=[niche.name] if niche else None,
            ),
            actor,
        )
    await log_system_event(
        db,
        "Primeira mensagem (prospecção)",
        kind="whatsapp",
        contact_id=contact.id,
        company_id=company.id,
        opportunity_id=opp.id,
        body=body[:5000],
        meta={"direction": "out", "sender": "prospecting", "niche": niche.name if niche else None},
    )
    contact.last_activity_at = now
    await db.flush()
    return item


async def mark_closed(db: AsyncSession, item: ProspectItem, status: str, reason: str) -> None:
    if item.status in FINAL:
        return
    item.status, item.reason = status, reason[:300]
    await db.flush()


# --- Contexto para o agente de atendimento ----------------------------------------------


async def niche_for_contact(db: AsyncSession, contact: Contact) -> dict[str, Any] | None:
    """Roteiro do nicho pelo qual este contato foi abordado.

    Procura pelo número (no modo teste a conversa acontece no número do dono, então o agente
    usa o nicho do último teste) e, se não achar, pelas tags da empresa do contato.
    """
    phones = [p.phone for p in contact.phones]
    item = None
    if phones:
        item = await db.scalar(
            select(ProspectItem)
            .where(ProspectItem.phone.in_(phones), ProspectItem.status.in_(("sent", "test")))
            .order_by(ProspectItem.sent_at.desc())
            .limit(1)
        )
    niche = await db.get(Niche, item.niche_id) if item else None
    company = await db.get(Company, item.company_id) if item else None
    if niche is None and contact.company_id:
        company = await db.get(Company, contact.company_id)
        tag_ids = [t.id for t in company.tags] if company else []
        if tag_ids:
            niche = await db.scalar(
                select(Niche).where(Niche.tag_id.in_(tag_ids), Niche.is_active.is_(True)).limit(1)
            )
    if niche is None:
        return None
    tag = await db.get(Tag, niche.tag_id)
    data = playbook(niche, tag.name if tag else None)
    data["company"] = company.name if company else None
    data["test_mode"] = bool(item and item.test_mode)
    return data
