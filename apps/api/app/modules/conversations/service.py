"""Conversas do WhatsApp registradas no CRM (substitui as colunas de status da planilha).

O n8n (agente de atendimento) chama:
- `inbound` a cada mensagem recebida: cria o contato se for novo, registra na timeline, marca
  que o lead respondeu (Novo lead → Primeiro contato) e interrompe o follow-up em andamento;
- `outbound` a cada mensagem enviada (IA, follow-up ou humano);
- `qualify` quando o lead demonstra interesse real (era o `salvar_lead` da planilha).
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import text
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.contacts import service as contacts_service
from app.modules.contacts.models import Contact
from app.modules.contacts.schemas import ContactIn, PhoneIn
from app.modules.conversations import funnel
from app.modules.opportunities import service as opp_service
from app.modules.opportunities.models import Opportunity
from app.modules.opportunities.schemas import MoveIn, OpportunityIn
from app.modules.pipelines.models import Stage
from app.modules.tags.service import resolve_tags
from app.modules.webhooks.service import contact_data, emit_event

OUTBOUND_LABEL = {
    "ai": "Mensagem enviada (IA)",
    "followup": "Follow-up enviado",
    "human": "Mensagem enviada (equipe)",
    "prospecting": "Primeira mensagem (prospecção)",
}


def phone_variants(raw: str) -> list[str]:
    """E.164 e a variante com/sem o 9 do celular (o WhatsApp às vezes manda sem o 9)."""
    e164 = text.normalize_phone(raw)
    if not e164:
        raise AppError(422, "invalid_phone", "Telefone inválido.")
    out = [e164]
    if e164.startswith("+55"):
        local = e164[5:]
        if len(local) == 9 and local[0] == "9":
            out.append(e164[:5] + local[1:])
        elif len(local) == 8 and local[0] in "6789":
            out.append(e164[:5] + "9" + local)
    return out


def canonical(raw: str) -> str:
    """Forma preferida para gravar: celular brasileiro sempre com o 9."""
    variants = phone_variants(raw)
    return max(variants, key=len)


async def find_contact(db: AsyncSession, phone: str) -> Contact | None:
    found = await contacts_service.find_by_emails_or_phones(db, [], phone_variants(phone))
    return found[0] if found else None


async def open_opportunity(db: AsyncSession, contact: Contact) -> Opportunity | None:
    p = await funnel.pipeline(db)
    return await db.scalar(
        select(Opportunity)
        .where(
            Opportunity.contact_id == contact.id,
            Opportunity.pipeline_id == p.id,
            Opportunity.status == "open",
            Opportunity.deleted_at.is_(None),
        )
        .order_by(Opportunity.created_at.desc())
        .limit(1)
    )


async def _create_contact(db: AsyncSession, phone: str, name: str | None, actor: User) -> Contact:
    number = canonical(phone)
    tags = await resolve_tags(db, names=["WhatsApp"])
    contact = await contacts_service.create_contact(
        db,
        ContactIn(
            name=(name or "").strip()[:200] or number,
            status="lead",
            source="WhatsApp",
            owner_id=actor.id,
            phones=[PhoneIn(phone=number, is_whatsapp=True, is_primary=True)],
            tag_ids=[t.id for t in tags],
        ),
        actor,
        allow_duplicate=True,
    )
    return contact


async def _move_forward(db: AsyncSession, opp: Opportunity, target: Stage, actor: User) -> bool:
    """Move só para a frente no funil (nunca rebaixa quem já está mais adiante)."""
    current = await db.get(Stage, opp.stage_id)
    if current is not None and funnel.rank(current) >= funnel.rank(target):
        return False
    await opp_service.move_opportunity(db, opp, MoveIn(stage_id=target.id), actor)
    return True


async def summary(db: AsyncSession, contact: Contact, *, is_new: bool = False) -> dict[str, Any]:
    opp = await open_opportunity(db, contact)
    stage = await db.get(Stage, opp.stage_id) if opp else None
    base = get_settings().public_url.rstrip("/")
    return {
        "contact_id": str(contact.id),
        "name": contact.name,
        "status": contact.status,
        "is_new": is_new,
        "phone": next((p.phone for p in contact.phones if p.is_whatsapp), None),
        "opportunity_id": str(opp.id) if opp else None,
        "stage": stage.name if stage else None,
        "interest": ", ".join(opp.products) if opp and opp.products else None,
        "opt_out": contact.consent_status == "opt_out",
        "url": f"{base}/contatos/{contact.id}",
    }


async def inbound(
    db: AsyncSession, phone: str, body: str, name: str | None, actor: User
) -> dict[str, Any]:
    contact = await find_contact(db, phone)
    is_new = contact is None
    if contact is None:
        contact = await _create_contact(db, phone, name, actor)
    elif name and contact.name == canonical(phone):
        contact.name = name.strip()[:200]  # trocamos o número pelo nome do WhatsApp
        contact.search_text = contacts_service.build_search_text(contact)
    now = datetime.now(UTC)
    opp = await open_opportunity(db, contact)
    await log_system_event(
        db,
        "Mensagem recebida (WhatsApp)",
        kind="whatsapp",
        contact_id=contact.id,
        company_id=contact.company_id,
        opportunity_id=opp.id if opp else None,
        body=body[:5000],
        meta={"direction": "in"},
    )
    contact.last_activity_at = now
    if opp is not None:
        await _move_forward(db, opp, await funnel.stage(db, funnel.CONTACTED), actor)
    from app.modules.followups.service import stop_for_contact

    await stop_for_contact(db, contact.id, "respondeu")
    await db.flush()
    return await summary(db, contact, is_new=is_new)


async def outbound(
    db: AsyncSession, phone: str, body: str, kind: str, actor: User
) -> dict[str, Any]:
    contact = await find_contact(db, phone)
    if contact is None:
        contact = await _create_contact(db, phone, None, actor)
    opp = await open_opportunity(db, contact)
    await log_system_event(
        db,
        OUTBOUND_LABEL.get(kind, "Mensagem enviada"),
        kind="whatsapp",
        contact_id=contact.id,
        company_id=contact.company_id,
        opportunity_id=opp.id if opp else None,
        actor=actor if kind == "human" else None,
        body=body[:5000],
        meta={"direction": "out", "sender": kind},
    )
    contact.last_activity_at = datetime.now(UTC)
    await db.flush()
    return await summary(db, contact)


async def qualify(
    db: AsyncSession,
    phone: str,
    name: str,
    interest: str,
    notes: str | None,
    actor: User,
) -> dict[str, Any]:
    contact = await find_contact(db, phone)
    is_new = contact is None
    if contact is None:
        contact = await _create_contact(db, phone, name, actor)
    elif name and contact.name in (canonical(phone), ""):
        contact.name = name.strip()[:200]
        contact.search_text = contacts_service.build_search_text(contact)
    if contact.status == "lead":
        contact.status = "prospect"  # demonstrou interesse real

    target = await funnel.stage(db, funnel.QUALIFIED)
    opp = await open_opportunity(db, contact)
    interest = interest.strip()[:100]
    if opp is None:
        opp = await opp_service.create_opportunity(
            db,
            OpportunityIn(
                title=f"{contact.name} · {interest}"[:200],
                contact_id=contact.id,
                company_id=contact.company_id,
                owner_id=actor.id,
                pipeline_id=target.pipeline_id,
                stage_id=target.id,
                products=[interest] if interest else None,
                source="WhatsApp",
                notes=notes,
            ),
            actor,
        )
    else:
        if interest and interest not in (opp.products or []):
            opp.products = [*(opp.products or []), interest]
        await _move_forward(db, opp, target, actor)
    await log_system_event(
        db,
        f"Lead qualificado no WhatsApp: {interest}",
        contact_id=contact.id,
        company_id=contact.company_id,
        opportunity_id=opp.id,
        body=notes,
    )
    contact.last_activity_at = datetime.now(UTC)
    await db.flush()
    await emit_event(
        db,
        "lead.qualified",
        {
            "contact": await contact_data(db, contact),
            "opportunity_id": opp.id,
            "interest": interest,
            "notes": notes,
        },
    )
    from app.modules.followups.service import start_for_trigger

    await start_for_trigger(db, "lead.qualified", contact.id, opp.id)
    return await summary(db, contact, is_new=is_new)


def contact_uuid(value: Any) -> uuid.UUID:
    return uuid.UUID(str(value))
