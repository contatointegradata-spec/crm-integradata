"""Captura automática de leads (webhooks de entrada).

Cada envio vira um `CaptureEvent` (log) e passa pelas regras da fonte:
1. lê os campos do payload aceitando nomes em português e inglês (`nome`/`name`...);
2. **deduplica** por e-mail/telefone: se o contato já existe, atualiza (tags, telefone
   novo, nota na timeline) em vez de criar outro;
3. cria a oportunidade (se o contato não tiver uma aberta) e a tarefa de primeiro contato;
4. emite o evento `lead.captured` para os webhooks de saída.

Idempotência: a mesma `Idempotency-Key` (ou `external_id`) na mesma fonte devolve o
resultado anterior em vez de criar outro lead (útil quando o n8n reenvia).
"""

import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import text
from app.core.clock import today_local
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import generate_token, hash_token, tokens_match
from app.modules.activities.service import log_system_event
from app.modules.audit.service import record_audit
from app.modules.auth.models import User
from app.modules.capture.models import CaptureEvent, CaptureSource
from app.modules.capture.schemas import SourceIn, SourceUpdate
from app.modules.contacts import service as contacts_service
from app.modules.contacts.models import Contact, ContactEmail, ContactPhone
from app.modules.contacts.schemas import ContactIn, EmailIn, PhoneIn
from app.modules.opportunities import service as opportunities_service
from app.modules.opportunities.models import Opportunity
from app.modules.opportunities.schemas import OpportunityIn
from app.modules.pipelines.models import Stage
from app.modules.tags.service import resolve_tags
from app.modules.tasks import service as tasks_service
from app.modules.tasks.schemas import TaskIn
from app.modules.webhooks.service import contact_data, emit_event

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

# Nomes de campo aceitos no payload (o primeiro que vier preenchido vence).
FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "nome", "full_name", "fullName", "nome_completo"),
    "email": ("email", "e-mail", "e_mail", "mail"),
    "phone": ("phone", "whatsapp", "telefone", "celular", "mobile", "phone_number"),
    "company": ("company", "empresa", "company_name", "razao_social"),
    "business_type": ("business_type", "businessType", "tipo_negocio", "tipoNegocio", "segmento"),
    "message": ("message", "mensagem", "observacoes", "observacao", "notes"),
    "city": ("city", "cidade"),
    "state": ("state", "uf", "estado"),
}
# utm_id: id da campanha (a Meta preenche com {{campaign.id}}); liga o lead à campanha.
TRACKING_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id")
PAGE_KEYS = ("page", "pagina", "url", "page_url")
REFERRER_KEYS = ("referrer", "referer")


@dataclass
class Lead:
    name: str
    email: str | None = None
    phone: str | None = None
    company: str | None = None
    business_type: str | None = None
    message: str | None = None
    city: str | None = None
    state: str | None = None
    tracking: dict[str, str] = field(default_factory=dict)

    def note(self, source_name: str) -> str:
        lines = [f"Origem: {source_name}"]
        if self.business_type:
            lines.append(f"Tipo de negócio: {self.business_type}")
        if self.company:
            lines.append(f"Empresa: {self.company}")
        if self.message:
            lines.append(f"Mensagem: {self.message}")
        for key, value in self.tracking.items():
            lines.append(f"{key}: {value}")
        return "\n".join(lines)


def _str(value: Any, limit: int) -> str | None:
    if value is None or isinstance(value, dict | list):
        return None
    cleaned = str(value).strip()
    return cleaned[:limit] if cleaned else None


def _pick(data: dict[str, Any], keys: tuple[str, ...], limit: int = 200) -> str | None:
    for key in keys:
        value = _str(data.get(key), limit)
        if value:
            return value
    return None


def unwrap(payload: dict[str, Any]) -> dict[str, Any]:
    """O n8n às vezes manda `{body: {...}}` (o item do Webhook inteiro). Aceita os dois."""
    body = payload.get("body")
    if isinstance(body, dict) and not _pick(payload, FIELD_ALIASES["name"]):
        return body
    return payload


def parse_lead(payload: dict[str, Any]) -> Lead:
    data = unwrap(payload)
    name = _pick(data, FIELD_ALIASES["name"])
    if not name:
        raise AppError(422, "invalid_payload", "Informe o nome do lead (campo `name` ou `nome`).")
    raw_email = _pick(data, FIELD_ALIASES["email"], 320)
    email = text.normalize_email_address(raw_email) if raw_email else None
    raw_phone = _pick(data, FIELD_ALIASES["phone"], 40)
    phone = text.normalize_phone(raw_phone) if raw_phone else None
    if not email and not phone:
        raise AppError(
            422,
            "invalid_payload",
            "Informe um e-mail ou telefone válido (campos `email` / `phone` / `whatsapp`).",
        )
    state = _pick(data, FIELD_ALIASES["state"], 2)
    tracking = {k: v for k in TRACKING_KEYS if (v := _str(data.get(k), 200))}
    if page := _pick(data, PAGE_KEYS, 500):
        tracking["page"] = page
    if referrer := _pick(data, REFERRER_KEYS, 500):
        tracking["referrer"] = referrer
    return Lead(
        name=name,
        email=email,
        phone=phone,
        company=_pick(data, FIELD_ALIASES["company"]),
        business_type=_pick(data, FIELD_ALIASES["business_type"], 80),
        message=_pick(data, FIELD_ALIASES["message"], 5000),
        city=_pick(data, FIELD_ALIASES["city"], 100),
        state=state.upper() if state and len(state) == 2 else None,
        tracking=tracking,
    )


# --- Fontes ----------------------------------------------------------------------------


def webhook_url(slug: str) -> str:
    return get_settings().public_url.rstrip("/") + f"/api/v1/capture/webhook/{slug}"


def _new_token() -> str:
    return f"cap_{generate_token(24)}"


def _set_token(source: CaptureSource) -> str:
    token = _new_token()
    source.token_hash = hash_token(token)
    source.token_hint = token[-4:]
    return token


async def list_sources(db: AsyncSession) -> list[CaptureSource]:
    return list((await db.execute(select(CaptureSource).order_by(CaptureSource.name))).scalars())


async def get_source(db: AsyncSession, source_id: uuid.UUID) -> CaptureSource:
    source = await db.get(CaptureSource, source_id)
    if not source:
        raise AppError(404, "not_found", "Fonte de captura não encontrada.")
    return source


async def _validate_rules(db: AsyncSession, source: CaptureSource) -> None:
    if source.owner_id and not await db.get(User, source.owner_id):
        raise AppError(422, "invalid_owner", "Responsável não encontrado.")
    if source.stage_id:
        stage = await db.get(Stage, source.stage_id)
        if not stage or stage.kind != "open":
            raise AppError(422, "invalid_stage", "Escolha uma etapa aberta.")
        if source.pipeline_id and stage.pipeline_id != source.pipeline_id:
            raise AppError(422, "invalid_stage", "A etapa não pertence a este pipeline.")
        source.pipeline_id = stage.pipeline_id


def _apply(source: CaptureSource, values: dict[str, Any]) -> None:
    for key, value in values.items():
        if key == "tag_names":
            value = list(dict.fromkeys(t.strip() for t in value if t and t.strip()))
        setattr(source, key, value)


async def create_source(db: AsyncSession, data: SourceIn) -> tuple[CaptureSource, str]:
    slug = data.slug.strip().lower()
    if not SLUG_RE.match(slug):
        raise AppError(
            422, "invalid_slug", "Use só letras minúsculas, números e hífen (ex.: site, meta-ads)."
        )
    if await db.scalar(select(CaptureSource.id).where(CaptureSource.slug == slug)):
        raise AppError(409, "slug_taken", "Já existe uma fonte com este identificador.")
    source = CaptureSource(
        name=data.name,
        slug=slug,
        is_active=True,
        contact_status="lead",
        tag_names=[],
        create_opportunity=True,
        create_task=True,
        task_due_days=0,
    )
    _apply(source, data.model_dump(exclude={"name", "slug"}, exclude_none=True))
    token = _set_token(source)
    await _validate_rules(db, source)
    db.add(source)
    await db.flush()
    await db.refresh(source, ["owner"])
    return source, token


async def update_source(db: AsyncSession, source: CaptureSource, data: SourceUpdate) -> None:
    values = data.model_dump(exclude_unset=True)
    for key in ("name", "is_active", "create_opportunity", "create_task", "contact_status"):
        if key in values and values[key] is None:
            values.pop(key)
    if "tag_names" in values and values["tag_names"] is None:
        values["tag_names"] = []
    _apply(source, values)
    await _validate_rules(db, source)
    await db.flush()
    await db.refresh(source, ["owner"])


async def rotate_token(db: AsyncSession, source: CaptureSource) -> str:
    token = _set_token(source)
    await db.flush()
    return token


async def authenticate_source(db: AsyncSession, slug: str, token: str | None) -> CaptureSource:
    source = (
        await db.execute(select(CaptureSource).where(CaptureSource.slug == slug))
    ).scalar_one_or_none()
    # Além do token da fonte, aceita uma API Key com escopo "write" (Authorization: Bearer crm_...):
    # assim os fluxos do n8n usam uma credencial só para captura e para o resto da API.
    by_api_key = False
    if source is not None and token and token.startswith("crm_"):
        from app.modules.api_keys import service as api_keys_service

        found = await api_keys_service.authenticate(db, token)
        by_api_key = found is not None and "write" in found[0].scopes
    # Mesma resposta para fonte inexistente e token errado: não revela quais fontes existem.
    if (
        source is None
        or not token
        or not (by_api_key or tokens_match(hash_token(token), source.token_hash))
    ):
        raise AppError(401, "invalid_capture_token", "Fonte ou token de captura inválido.")
    if not source.is_active:
        raise AppError(403, "source_inactive", "Esta fonte de captura está desativada.")
    return source


# --- Eventos ---------------------------------------------------------------------------


async def find_event(db: AsyncSession, slug: str, key: str | None) -> CaptureEvent | None:
    if not key:
        return None
    stmt = select(CaptureEvent).where(
        CaptureEvent.source_slug == slug, CaptureEvent.idempotency_key == key
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def get_event(db: AsyncSession, event_id: uuid.UUID) -> CaptureEvent:
    event = await db.get(CaptureEvent, event_id)
    if not event:
        raise AppError(404, "not_found", "Captura não encontrada.")
    return event


async def record_error(
    db: AsyncSession,
    *,
    source: CaptureSource,
    payload: dict[str, Any],
    idempotency_key: str | None,
    ip: str | None,
    message: str,
    event_id: uuid.UUID | None = None,
) -> CaptureEvent:
    """Guarda o envio com erro (depois de um rollback) para poder reprocessar."""
    event = await db.get(CaptureEvent, event_id) if event_id else None
    if event is None:
        event = CaptureEvent(
            source_id=source.id,
            source_slug=source.slug,
            idempotency_key=idempotency_key,
            payload=payload,
            ip=ip,
        )
        db.add(event)
    event.status = "error"
    event.error = message[:2000]
    await db.flush()
    return event


async def _actor(db: AsyncSession, source: CaptureSource) -> User:
    """Quem "cria" os registros: o responsável da fonte ou o primeiro admin ativo."""
    owner = source.owner
    if owner and owner.is_active and owner.deleted_at is None:
        return owner
    admin = (
        await db.execute(
            select(User)
            .where(User.role == "admin", User.is_active.is_(True), User.deleted_at.is_(None))
            .order_by(User.created_at)
            .limit(1)
        )
    ).scalar_one_or_none()
    if admin is None:
        raise AppError(422, "no_owner", "Não há usuário ativo para ser o responsável pelo lead.")
    return admin


async def _merge_into(db: AsyncSession, contact: Contact, lead: Lead, tags: list[Any]) -> None:
    """Contato já existe: completa dados sem sobrescrever o que foi editado à mão."""
    if lead.email and all(e.email != lead.email for e in contact.emails):
        contact.emails.append(ContactEmail(email=lead.email, is_primary=not contact.emails))
    if lead.phone and all(p.phone != lead.phone for p in contact.phones):
        contact.phones.append(
            ContactPhone(phone=lead.phone, is_whatsapp=True, is_primary=not contact.phones)
        )
    current = {t.id for t in contact.tags}
    contact.tags.extend(t for t in tags if t.id not in current)
    contact.city = contact.city or lead.city
    contact.state = contact.state or lead.state
    contact.search_text = contacts_service.build_search_text(contact)
    await db.flush()


async def process(
    db: AsyncSession,
    source: CaptureSource,
    payload: dict[str, Any],
    *,
    idempotency_key: str | None,
    ip: str | None,
    event: CaptureEvent | None = None,
) -> CaptureEvent:
    """Aplica as regras da fonte a um envio. Quem chama faz commit (ou rollback no erro)."""
    lead = parse_lead(payload)
    actor = await _actor(db, source)
    owner_id = actor.id
    tag_names = [*(source.tag_names or []), *([lead.business_type] if lead.business_type else [])]
    tags = await resolve_tags(db, names=tag_names)

    found = await contacts_service.find_by_emails_or_phones(
        db, [lead.email] if lead.email else [], [lead.phone] if lead.phone else []
    )
    if found:
        contact = found[0]
        status = "updated"
        await _merge_into(db, contact, lead, tags)
    else:
        status = "created"
        contact = await contacts_service.create_contact(
            db,
            ContactIn(
                name=lead.name,
                status=source.contact_status,
                source=source.name,
                owner_id=owner_id,
                company_name=lead.company,
                city=lead.city,
                state=lead.state,
                emails=[EmailIn(email=lead.email, is_primary=True)] if lead.email else [],
                phones=(
                    [PhoneIn(phone=lead.phone, is_whatsapp=True, is_primary=True)]
                    if lead.phone
                    else []
                ),
                tag_ids=[t.id for t in tags],
            ),
            actor,
            allow_duplicate=True,
        )

    now = datetime.now(UTC)
    await log_system_event(
        db,
        f"Lead recebido: {source.name}",
        contact_id=contact.id,
        company_id=contact.company_id,
        body=lead.note(source.name),
        meta={"capture_source": source.slug, **lead.tracking},
    )
    contact.last_activity_at = now

    opportunity: Opportunity | None = None
    if source.create_opportunity:
        has_open = await db.scalar(
            select(Opportunity.id)
            .where(
                Opportunity.contact_id == contact.id,
                Opportunity.status == "open",
                Opportunity.deleted_at.is_(None),
            )
            .limit(1)
        )
        if not has_open:
            title = f"{contact.name} · {lead.business_type or source.name}"
            opportunity = await opportunities_service.create_opportunity(
                db,
                OpportunityIn(
                    title=title[:200],
                    contact_id=contact.id,
                    company_id=contact.company_id,
                    owner_id=owner_id,
                    pipeline_id=source.pipeline_id,
                    stage_id=source.stage_id,
                    source=source.name,
                    notes=lead.message,
                ),
                actor,
            )

    task_id: uuid.UUID | None = None
    if source.create_task and (status == "created" or opportunity is not None):
        task = await tasks_service.create_task(
            db,
            TaskIn(
                title=f"Primeiro contato: {contact.name}"[:200],
                description=lead.note(source.name),
                kind="whatsapp" if lead.phone else "email",
                priority="high",
                due_date=today_local() + timedelta(days=source.task_due_days),
                assignee_id=owner_id,
                contact_id=contact.id,
                opportunity_id=opportunity.id if opportunity else None,
            ),
            actor,
        )
        task_id = task.id

    if event is None:
        event = CaptureEvent(
            source_id=source.id,
            source_slug=source.slug,
            idempotency_key=idempotency_key,
            payload=payload,
            ip=ip,
        )
        db.add(event)
    event.status = status
    event.error = None
    event.tracking = lead.tracking or None
    event.contact_id = contact.id
    event.opportunity_id = opportunity.id if opportunity else None
    event.task_id = task_id
    source.last_captured_at = now
    await db.flush()

    await emit_event(
        db,
        "lead.captured",
        {
            "capture_id": event.id,
            "status": status,
            "source": {"slug": source.slug, "name": source.name},
            "contact": await contact_data(db, contact),
            "opportunity_id": event.opportunity_id,
            "task_id": task_id,
            "business_type": lead.business_type,
            "message": lead.message,
            "tracking": lead.tracking,
        },
    )
    await record_audit(
        db,
        action=f"capture.{status}",
        entity_type="contact",
        entity_id=contact.id,
        changes={"source": source.slug, "capture_id": str(event.id)},
        ip=ip,
    )
    return event


async def list_events(
    db: AsyncSession,
    *,
    source_id: uuid.UUID | None,
    status: str | None,
    cursor: str | None,
    limit: int,
) -> tuple[list[CaptureEvent], str | None]:
    from app.core.pagination import build_page, paginate

    stmt = select(CaptureEvent)
    if source_id:
        stmt = stmt.where(CaptureEvent.source_id == source_id)
    if status:
        stmt = stmt.where(CaptureEvent.status == status)
    stmt = paginate(
        stmt,
        sort_col=CaptureEvent.created_at,
        id_col=CaptureEvent.id,
        descending=True,
        cursor=cursor,
        limit=limit,
    )
    rows = list((await db.execute(stmt)).scalars())
    return build_page(rows, limit=limit, sort_attr="created_at")


logger = logging.getLogger("app.capture")


async def ingest(
    db: AsyncSession,
    source: CaptureSource,
    payload: dict[str, Any],
    *,
    idempotency_key: str | None,
    ip: str | None,
) -> tuple[CaptureEvent, bool]:
    """Recebe um lead com idempotência e registro de erro; faz commit.

    Usado pelo webhook público, pelos formulários embutíveis e pelo Lead Ads da Meta.
    Devolve `(evento, repetido)`: `repetido=True` quando a mesma chave já tinha sido
    processada (devolve o resultado anterior sem criar nada). Em erro, grava o evento com
    status "error" (para reprocessar depois) e levanta `AppError` 4xx.
    """
    slug = source.slug
    existing = await find_event(db, slug, idempotency_key)
    if existing is not None and existing.status != "error":
        return existing, True

    source_id, existing_id = source.id, existing.id if existing else None
    try:
        event = await process(
            db, source, payload, idempotency_key=idempotency_key, ip=ip, event=existing
        )
        await db.commit()
    except IntegrityError:
        # Dois envios simultâneos com a mesma chave: o outro venceu, devolve o dele.
        await db.rollback()
        winner = await find_event(db, slug, idempotency_key)
        if winner is None:
            raise
        return winner, True
    except Exception as exc:
        await db.rollback()
        message = exc.message if isinstance(exc, AppError) else "Erro inesperado ao processar."
        if not isinstance(exc, AppError):
            logger.exception("falha na captura", extra={"source": slug})
        source = await get_source(db, source_id)
        event = await record_error(
            db,
            source=source,
            payload=payload,
            idempotency_key=idempotency_key,
            ip=ip,
            message=message,
            event_id=existing_id,
        )
        await db.commit()
        raise AppError(
            exc.status_code if isinstance(exc, AppError) and exc.status_code < 500 else 422,
            "capture_failed",
            message,
            details={"event_id": str(event.id)},
        ) from exc

    from app.modules.webhooks.service import kick_if_needed

    await kick_if_needed(db)
    return event, False


async def ensure_source(
    db: AsyncSession,
    slug: str,
    name: str,
    *,
    tag_names: list[str] | None = None,
    create_opportunity: bool = True,
    create_task: bool = True,
) -> CaptureSource:
    """Fonte de captura usada internamente (WhatsApp, planilha, busca IA...). Criada na 1ª vez;
    depois as regras podem ser ajustadas na tela Captura."""
    source = await db.scalar(select(CaptureSource).where(CaptureSource.slug == slug))
    if source is None:
        source, _ = await create_source(
            db,
            SourceIn(
                name=name,
                slug=slug,
                tag_names=tag_names or [],
                create_opportunity=create_opportunity,
                create_task=create_task,
            ),
        )
        await db.flush()
    return source
