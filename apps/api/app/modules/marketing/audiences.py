"""Públicos personalizados e semelhantes (remarketing) da conta de anúncios.

Tipos que o CRM cria (todos ficam também no Gerenciador da Meta):

- **page**: quem interagiu com a Página do Facebook (curtiu, comentou, mandou mensagem...).
- **instagram**: quem interagiu com o perfil do Instagram da empresa.
- **website**: visitantes do site (pixel), todos ou só quem fez um evento (Lead, Purchase...).
- **customer_list**: contatos do CRM (todos ou de uma tag), enviados em SHA-256.
- **lookalike**: pessoas parecidas com um público de origem (1% a 10% do Brasil).

Fluxo típico de quem começa uma Página nova: campanha de Engajamento → público "quem
interagiu nos últimos 60 dias" → campanha de Leads/Vendas só para esse público (remarketing) →
semelhante desse público para escalar.

Regras da Meta: engajamento até 365 dias, site até 180; o público precisa de ~100 pessoas para
veicular; listas de clientes exigem aceitar os termos de públicos personalizados uma vez.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.text import fold
from app.modules.contacts.models import Contact
from app.modules.marketing import accounts
from app.modules.marketing.meta.client import MetaError
from app.modules.marketing.models import MetaAudience, MetaConnection
from app.modules.marketing.service import client_for, get_connection, require_connection
from app.modules.tags.models import Tag

PAGE_EVENTS = {
    "page_engaged": "Qualquer interação com a Página",
    "page_visited": "Visitou a Página",
    "page_messaged": "Mandou mensagem para a Página",
}
IG_EVENTS = {
    "ig_business_profile_all": "Qualquer interação com o perfil",
    "ig_business_profile_engaged": "Interagiu com publicação ou anúncio",
    "ig_user_messaged_business": "Mandou mensagem no Direct",
    "ig_business_profile_visit": "Visitou o perfil",
}
WEBSITE_EVENTS = {
    "all": "Todos os visitantes",
    "Lead": "Lead",
    "Purchase": "Compra",
    "CompleteRegistration": "Cadastro concluído",
    "Contact": "Contato",
    "InitiateCheckout": "Início da finalização da compra",
    "AddToCart": "Adicionar ao carrinho",
    "ViewContent": "Visualização de conteúdo",
}
MAX_RETENTION = {"page": 365, "instagram": 365, "website": 180}
UPLOAD_BATCH = 10000
CUSTOMER_SCHEMA = ["EMAIL", "PHONE", "FN", "LN", "CT", "ST", "COUNTRY", "EXTERN_ID"]
TOS_HINT = (
    " Aceite os termos de públicos personalizados uma vez em "
    "business.facebook.com/ads/manage/customaudiences/tos/ e tente de novo."
)


def options() -> dict[str, Any]:
    """Opções para a tela (eventos de cada tipo e retenções máximas)."""

    def pairs(d: dict[str, str]) -> list[dict[str, str]]:
        return [{"key": k, "label": v} for k, v in d.items()]

    return {
        "page": pairs(PAGE_EVENTS),
        "instagram": pairs(IG_EVENTS),
        "website": pairs(WEBSITE_EVENTS),
        "max_retention": MAX_RETENTION,
    }


def _sha(value: str | None) -> str:
    value = (value or "").strip().lower()
    return hashlib.sha256(value.encode()).hexdigest() if value else ""


def _kind_of(item: dict[str, Any]) -> str:
    subtype = item.get("subtype")
    if subtype == "LOOKALIKE":
        return "lookalike"
    if subtype == "CUSTOM":
        return "customer_list"
    if subtype == "WEBSITE":
        return "website"
    return "other"


# --- Sincronizar -----------------------------------------------------------------------------


async def sync(
    db: AsyncSession, *, transport: httpx.AsyncBaseTransport | None = None
) -> list[MetaAudience]:
    conn = await require_connection(db, ads=True)
    account = conn.ad_account_id or ""
    seen: set[str] = set()
    now = datetime.now(UTC)
    async with client_for(conn, transport) as client:
        async for item in client.paginate(
            f"{account}/customaudiences",
            {
                "fields": "id,name,subtype,description,approximate_count_lower_bound,"
                "approximate_count_upper_bound,delivery_status",
                "limit": 100,
            },
        ):
            external_id = str(item["id"])
            seen.add(external_id)
            row = await db.scalar(
                select(MetaAudience).where(MetaAudience.external_id == external_id)
            )
            if row is None:
                row = MetaAudience(
                    external_id=external_id,
                    ad_account_id=account,
                    kind=_kind_of(item),
                    source={},
                    created_in_crm=False,
                )
                db.add(row)
            row.name = item.get("name") or row.name or external_id
            row.subtype = item.get("subtype")
            row.description = item.get("description")
            row.size_lower = item.get("approximate_count_lower_bound")
            row.size_upper = item.get("approximate_count_upper_bound")
            row.delivery_status = ((item.get("delivery_status") or {}).get("description") or "")[
                :200
            ] or None
            row.synced_at = now
    # Públicos apagados no Gerenciador somem daqui também.
    for row in (
        await db.execute(select(MetaAudience).where(MetaAudience.ad_account_id == account))
    ).scalars():
        if row.external_id not in seen:
            await db.delete(row)
    await db.flush()
    return await list_audiences(db)


async def list_audiences(db: AsyncSession) -> list[MetaAudience]:
    """Públicos da conta de anúncios da conta de marketing atual."""
    conn = await get_connection(db)
    account = conn.ad_account_id if conn else None
    return list(
        (
            await db.execute(
                select(MetaAudience)
                .where(MetaAudience.ad_account_id == account)
                .order_by(MetaAudience.created_at.desc())
            )
        ).scalars()
    )


async def get_audience(db: AsyncSession, external_id: str) -> MetaAudience:
    conn = await get_connection(db)
    row = await db.scalar(
        select(MetaAudience).where(
            MetaAudience.external_id == external_id,
            MetaAudience.ad_account_id == (conn.ad_account_id if conn else None),
        )
    )
    if row is None:
        raise AppError(404, "not_found", "Público não encontrado (sincronize com a Meta).")
    return row


# --- Criar -----------------------------------------------------------------------------------


def engagement_rule(
    kind: str, conn: MetaConnection, event: str, retention_days: int, url_contains: str = ""
) -> dict[str, Any]:
    """Regra do público no formato da Meta (`rule` de /customaudiences)."""
    seconds = retention_days * 86400
    if kind == "page":
        source = {"id": conn.page_id, "type": "page"}
        flt = {"field": "event", "operator": "eq", "value": event}
    elif kind == "instagram":
        source = {"id": conn.ig_user_id, "type": "ig_business"}
        flt = {"field": "event", "operator": "eq", "value": event}
    else:
        source = {"id": conn.pixel_id, "type": "pixel"}
        flt = (
            {"field": "url", "operator": "i_contains", "value": url_contains}
            if event == "all"
            else {"field": "event", "operator": "eq", "value": event}
        )
    return {
        "inclusions": {
            "operator": "or",
            "rules": [
                {
                    "event_sources": [source],
                    "retention_seconds": seconds,
                    "filter": {"operator": "and", "filters": [flt]},
                }
            ],
        }
    }


async def _create(
    db: AsyncSession,
    conn: MetaConnection,
    params: dict[str, Any],
    *,
    kind: str,
    source: dict[str, Any],
    transport: httpx.AsyncBaseTransport | None,
) -> MetaAudience:
    async with client_for(conn, transport) as client:
        try:
            res = await client.post(f"{conn.ad_account_id}/customaudiences", params)
        except MetaError as exc:
            if "terms" in (exc.meta.get("message") or "").lower():
                exc.message += TOS_HINT
            raise
    row = MetaAudience(
        external_id=str(res["id"]),
        ad_account_id=conn.ad_account_id or "",
        name=params["name"],
        kind=kind,
        subtype=params.get("subtype"),
        description=params.get("description"),
        source=source,
        created_in_crm=True,
        synced_at=datetime.now(UTC),
    )
    db.add(row)
    await db.flush()
    return row


async def create_engagement(
    db: AsyncSession,
    *,
    kind: str,
    name: str,
    event: str,
    retention_days: int,
    url_contains: str = "",
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaAudience:
    conn = await require_connection(db, ads=True)
    events = {"page": PAGE_EVENTS, "instagram": IG_EVENTS, "website": WEBSITE_EVENTS}.get(kind)
    if events is None or event not in events:
        raise AppError(422, "invalid_event", "Escolha o tipo de interação.")
    if not 1 <= retention_days <= MAX_RETENTION[kind]:
        raise AppError(
            422, "invalid_retention", f"Período de 1 a {MAX_RETENTION[kind]} dias para este tipo."
        )
    if kind == "page" and not conn.page_id:
        raise AppError(409, "no_page", "Escolha a Página do Facebook em Integrações.")
    if kind == "instagram" and not conn.ig_user_id:
        raise AppError(409, "no_instagram", "Ligue o Instagram à Página em Integrações.")
    if kind == "website" and not conn.pixel_id:
        raise AppError(409, "no_pixel", "Escolha o pixel em Marketing > Pixel e conversões.")
    rule = engagement_rule(kind, conn, event, retention_days, url_contains)
    params = {
        "name": name,
        "rule": rule,
        "prefill": True,  # inclui quem já interagiu no período (não só daqui pra frente)
        "description": f"Criado pelo CRM: {events[event]}, últimos {retention_days} dias",
    }
    return await _create(
        db,
        conn,
        params,
        kind=kind,
        source={"event": event, "retention_days": retention_days, "url_contains": url_contains},
        transport=transport,
    )


async def _customer_rows(db: AsyncSession, tag_id: str | None) -> list[list[str]]:
    """Linhas da lista de clientes, já em SHA-256. Quem pediu para sair (opt_out) não vai."""
    stmt = select(Contact).where(Contact.deleted_at.is_(None), Contact.consent_status != "opt_out")
    if tag_id:
        stmt = stmt.where(Contact.tags.any(Tag.id == uuid.UUID(str(tag_id))))
    rows: list[list[str]] = []
    for contact in (await db.execute(stmt)).scalars():
        names = fold(contact.name or "").split()
        base = [
            _sha(names[0]) if names else "",
            _sha(names[-1]) if len(names) > 1 else "",
            _sha(fold(contact.city or "").replace(" ", "")),
            _sha(contact.state),
            _sha("br"),
            _sha(str(contact.id)),
        ]
        emails = [e.email for e in contact.emails] or [""]
        phones = [p.phone.lstrip("+") for p in contact.phones] or [""]
        if emails == [""] and phones == [""]:
            continue  # sem e-mail nem telefone a Meta não consegue achar a pessoa
        # Uma linha por e-mail/telefone (a Meta junta pela mesma pessoa).
        for i in range(max(len(emails), len(phones))):
            email = emails[i] if i < len(emails) else ""
            phone = phones[i] if i < len(phones) else ""
            rows.append([_sha(email), _sha(phone), *base])
    return rows


async def upload_customers(
    db: AsyncSession,
    audience: MetaAudience,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> int:
    """Envia (ou reenvia) os contatos do CRM para a lista. A Meta junta os repetidos."""
    await accounts.require_house(
        db, "A lista de contatos do CRM só pode ir para a conta da Integradata."
    )
    conn = await require_connection(db, ads=True)
    rows = await _customer_rows(db, (audience.source or {}).get("tag_id"))
    if not rows:
        raise AppError(422, "no_contacts", "Nenhum contato com e-mail ou telefone para enviar.")
    session_id = secrets.randbelow(2**62) + 1  # identifica os lotes do mesmo envio
    batches = [rows[i : i + UPLOAD_BATCH] for i in range(0, len(rows), UPLOAD_BATCH)]
    async with client_for(conn, transport) as client:
        for seq, batch in enumerate(batches, start=1):
            await client.post(
                f"{audience.external_id}/users",
                {
                    "payload": {"schema": CUSTOMER_SCHEMA, "data": batch},
                    "session": {
                        "session_id": session_id,
                        "batch_seq": seq,
                        "last_batch_flag": seq == len(batches),
                        "estimated_num_total": len(rows),
                    },
                },
            )
    audience.last_upload_at = datetime.now(UTC)
    audience.last_upload_count = len(rows)
    await db.flush()
    return len(rows)


async def create_customer_list(
    db: AsyncSession,
    *,
    name: str,
    tag_id: uuid.UUID | None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaAudience:
    await accounts.require_house(
        db, "A lista de contatos do CRM só pode ir para a conta da Integradata."
    )
    conn = await require_connection(db, ads=True)
    tag_name = None
    if tag_id:
        tag = await db.get(Tag, tag_id)
        if tag is None:
            raise AppError(422, "invalid_tag", "Tag não encontrada.")
        tag_name = tag.name
    if not await _customer_rows(db, str(tag_id) if tag_id else None):
        raise AppError(422, "no_contacts", "Nenhum contato com e-mail ou telefone para enviar.")
    params = {
        "name": name,
        "subtype": "CUSTOM",
        "customer_file_source": "USER_PROVIDED_ONLY",
        "description": f"Contatos do CRM{f' com a tag {tag_name}' if tag_name else ''}",
    }
    audience = await _create(
        db,
        conn,
        params,
        kind="customer_list",
        source={"tag_id": str(tag_id) if tag_id else None, "tag_name": tag_name},
        transport=transport,
    )
    await upload_customers(db, audience, transport=transport)
    return audience


async def create_lookalike(
    db: AsyncSession,
    *,
    name: str,
    origin_id: str,
    ratio_pct: int,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaAudience:
    conn = await require_connection(db, ads=True)
    if not 1 <= ratio_pct <= 10:
        raise AppError(422, "invalid_ratio", "Escolha de 1% a 10%.")
    origin = await get_audience(db, origin_id)
    params = {
        "name": name,
        "subtype": "LOOKALIKE",
        "origin_audience_id": origin.external_id,
        "lookalike_spec": {"type": "similarity", "country": "BR", "ratio": ratio_pct / 100},
        "description": f"{ratio_pct}% do Brasil parecido com {origin.name}",
    }
    return await _create(
        db,
        conn,
        params,
        kind="lookalike",
        source={"origin_id": origin.external_id, "origin_name": origin.name, "ratio": ratio_pct},
        transport=transport,
    )


async def delete(
    db: AsyncSession, audience: MetaAudience, *, transport: httpx.AsyncBaseTransport | None = None
) -> None:
    conn = await require_connection(db, ads=True)
    async with client_for(conn, transport) as client:
        await client.delete(audience.external_id)
    await db.delete(audience)
    await db.flush()
