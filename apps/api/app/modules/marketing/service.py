"""Marketing (Meta): conexão, sincronização, painel com atribuição pelo CRM e Lead Ads.

Fluxo:
1. O admin cola o token do System User (+ App Secret) → `connect` valida na Meta e lista
   contas de anúncio, Páginas e Instagram. Ao escolher (`select_assets`), o CRM guarda o token
   da Página e inscreve o app no webhook `leadgen` da Página.
2. `sync` (worker a cada hora ou botão) copia campanhas, conjuntos, anúncios e as métricas
   diárias por campanha dos últimos N dias para o banco.
3. `summary` monta o painel: números da Meta + o que o CRM sabe (leads, oportunidades ganhas)
   → CPL, CAC e ROAS reais.
4. O webhook do Lead Ads chega em `handle_leadgen` e vira captura (contato/oportunidade/tarefa).
"""

import hashlib
import hmac
import logging
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_tz, today_local
from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt
from app.core.errors import AppError
from app.core.money import q
from app.core.security import generate_token
from app.modules.capture import service as capture_service
from app.modules.capture.models import CaptureEvent, CaptureSource
from app.modules.marketing import accounts
from app.modules.marketing.meta.client import MetaClient, MetaError
from app.modules.marketing.models import (
    MetaAd,
    MetaAdSet,
    MetaCampaign,
    MetaConnection,
    MetaInsightDaily,
    MetaLeadEvent,
)
from app.modules.opportunities.models import Opportunity

logger = logging.getLogger("app.marketing")

# Permissões que cada recurso usa (mostradas como "faltando" na tela de conexão).
PERMISSIONS = {
    "ads_read": "Ler campanhas e métricas",
    "ads_management": "Criar e alterar campanhas",
    "business_management": "Acessar ativos do Business Manager",
    "pages_show_list": "Listar Páginas",
    "pages_read_engagement": "Ler a Página e as publicações",
    "pages_manage_posts": "Publicar na Página",
    "pages_manage_metadata": "Inscrever o webhook do Lead Ads",
    "pages_manage_ads": "Usar a Página em anúncios",
    "leads_retrieval": "Baixar os leads dos formulários",
    "instagram_basic": "Ler a conta do Instagram",
    "instagram_content_publish": "Publicar no Instagram",
    "instagram_manage_insights": "Métricas do Instagram",
    "read_insights": "Métricas da Página",
}
LEAD_SOURCE_SLUG = "meta-lead-ads"
# Origens (utm_source) que contam como "veio da Meta" na atribuição.
META_SOURCES = {"facebook", "fb", "instagram", "ig", "meta", "facebook_ads", "meta_ads"}
LEAD_ACTIONS = ("lead", "onsite_conversion.lead_grouped", "offsite_conversion.fb_pixel_lead")
MESSAGE_ACTION = "onsite_conversion.messaging_conversation_started_7d"

CAMPAIGN_FIELDS = (
    "id,name,objective,status,effective_status,daily_budget,lifetime_budget,"
    "start_time,stop_time,created_time"
)
ADSET_FIELDS = (
    "id,name,campaign_id,status,effective_status,daily_budget,lifetime_budget,"
    "optimization_goal,targeting,start_time,end_time"
)
AD_FIELDS = "id,name,adset_id,campaign_id,status,effective_status,creative{id,thumbnail_url}"
INSIGHT_FIELDS = "campaign_id,spend,impressions,reach,clicks,inline_link_clicks,frequency,actions"


# --- Utilidades ---------------------------------------------------------------------------


def from_minor(value: Any) -> Decimal | None:
    """Orçamentos da Meta vêm em centavos (string). "5000" → Decimal("50.00")."""
    if value in (None, "", "0"):
        return None
    return q(Decimal(str(value)) / 100)


def to_minor(value: Decimal) -> int:
    return int((value * 100).to_integral_value())


def parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z"):
        try:
            return datetime.strptime(str(value), fmt)
        except ValueError:
            continue
    return None


def action_value(actions: list[dict[str, Any]] | None, kind: str) -> int:
    for a in actions or []:
        if a.get("action_type") == kind:
            try:
                return int(float(a.get("value") or 0))
            except ValueError:
                return 0
    return 0


# --- Conexão ------------------------------------------------------------------------------


async def get_connection(db: AsyncSession) -> MetaConnection | None:
    """Conexão da conta de marketing atual (header `X-Marketing-Account`; padrão: a casa)."""
    account_id = await accounts.current_account_id(db)
    return await db.scalar(select(MetaConnection).where(MetaConnection.account_id == account_id))


async def house_connection(db: AsyncSession) -> MetaConnection | None:
    """Conexão da Integradata, qualquer que seja a conta selecionada (CAPI, funil do CRM)."""
    house = await accounts.house_account(db)
    return await db.scalar(select(MetaConnection).where(MetaConnection.account_id == house.id))


def campaign_ids(conn: MetaConnection | None) -> Any:
    """Subconsulta com os ids das campanhas da conta de anúncios da conexão."""
    return select(MetaCampaign.external_id).where(
        MetaCampaign.ad_account_id == (conn.ad_account_id if conn else None)
    )


async def require_connection(db: AsyncSession, *, ads: bool = False) -> MetaConnection:
    conn = await get_connection(db)
    if conn is None:
        raise AppError(409, "meta_not_connected", "Conecte a Meta em Configurações > Integrações.")
    if ads and not conn.ad_account_id:
        raise AppError(409, "meta_no_ad_account", "Escolha a conta de anúncios da Meta.")
    return conn


def client_for(
    conn: MetaConnection, transport: httpx.AsyncBaseTransport | None = None
) -> MetaClient:
    secret = decrypt(conn.app_secret_enc) if conn.app_secret_enc else None
    return MetaClient(decrypt(conn.access_token_enc), app_secret=secret, transport=transport)


async def _discover(client: MetaClient) -> dict[str, Any]:
    me = await client.get("me", {"fields": "id,name"})
    perms = await client.get("me/permissions")
    granted = sorted(p["permission"] for p in perms.get("data", []) if p.get("status") == "granted")
    accounts = [
        {
            "id": a["id"],
            "name": a.get("name") or a["id"],
            "currency": a.get("currency"),
            "timezone_name": a.get("timezone_name"),
            "status": a.get("account_status"),
        }
        async for a in client.paginate(
            "me/adaccounts", {"fields": "id,name,currency,timezone_name,account_status"}
        )
    ]
    pages = [
        {
            "id": p["id"],
            "name": p.get("name") or p["id"],
            "instagram": (
                {
                    "id": p["instagram_business_account"]["id"],
                    "username": p["instagram_business_account"].get("username"),
                }
                if p.get("instagram_business_account")
                else None
            ),
        }
        async for p in client.paginate(
            "me/accounts", {"fields": "id,name,instagram_business_account{id,username}"}
        )
    ]
    return {"me": me, "permissions": granted, "ad_accounts": accounts, "pages": pages}


async def connect(
    db: AsyncSession,
    token: str,
    app_secret: str | None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> tuple[MetaConnection, dict[str, Any]]:
    """Valida o token na Meta e salva (criptografado). Devolve as opções de ativos."""
    async with MetaClient(token, app_secret=app_secret, transport=transport) as client:
        found = await _discover(client)
    conn = await get_connection(db)
    if conn is None:
        conn = MetaConnection(
            verify_token=generate_token(16),
            permissions=[],
            account_id=await accounts.current_account_id(db),
        )
        db.add(conn)
    conn.access_token_enc = encrypt(token)
    conn.app_secret_enc = encrypt(app_secret) if app_secret else None
    conn.meta_user_id = found["me"].get("id")
    conn.meta_user_name = found["me"].get("name")
    conn.permissions = found["permissions"]
    conn.status, conn.last_error = "connected", None
    await db.flush()
    await ensure_lead_source(db)
    return conn, found


async def house_credentials(db: AsyncSession) -> tuple[str, str | None]:
    """Token e App Secret da Integradata, para conectar um cliente com o mesmo System User.

    Em agência, o cliente compartilha a conta de anúncios e a Página com o Business Manager da
    Integradata; o System User de lá já enxerga os ativos do cliente.
    """
    house = await house_connection(db)
    if house is None:
        raise AppError(409, "meta_not_connected", "Conecte primeiro a Meta da Integradata.")
    secret = decrypt(house.app_secret_enc) if house.app_secret_enc else None
    return decrypt(house.access_token_enc), secret


async def options(
    db: AsyncSession, *, transport: httpx.AsyncBaseTransport | None = None
) -> dict[str, Any]:
    conn = await require_connection(db)
    async with client_for(conn, transport) as client:
        return await _discover(client)


async def select_assets(
    db: AsyncSession,
    *,
    ad_account_id: str | None,
    page_id: str | None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaConnection:
    conn = await require_connection(db)
    async with client_for(conn, transport) as client:
        if ad_account_id:
            acc = await client.get(ad_account_id, {"fields": "id,name,currency,timezone_name"})
            if conn.ad_account_id and conn.ad_account_id != acc["id"]:
                # Pixel pertence à conta de anúncios: trocar de conta desliga a CAPI.
                conn.pixel_id = conn.pixel_name = None
                conn.capi_enabled = False
            conn.ad_account_id = acc["id"]
            conn.ad_account_name = acc.get("name")
            conn.currency = acc.get("currency")
            conn.timezone_name = acc.get("timezone_name")
        if page_id:
            # O token da Página vem de /me/accounts (o do System User não publica na Página).
            page = await client.get(
                page_id, {"fields": "id,name,access_token,instagram_business_account{id,username}"}
            )
            conn.page_id = page["id"]
            conn.page_name = page.get("name")
            if page.get("access_token"):
                conn.page_token_enc = encrypt(page["access_token"])
            ig = page.get("instagram_business_account") or {}
            conn.ig_user_id = ig.get("id")
            conn.ig_username = ig.get("username")
            conn.leadgen_subscribed = False
            if page.get("access_token"):
                try:
                    await client.post(
                        f"{page_id}/subscribed_apps",
                        {"subscribed_fields": "leadgen"},
                        token=page["access_token"],
                    )
                    conn.leadgen_subscribed = True
                except MetaError as exc:  # sem pages_manage_metadata: o resto funciona
                    conn.last_error = exc.message
    await db.flush()
    return conn


async def disconnect(db: AsyncSession) -> None:
    conn = await get_connection(db)
    if conn is not None:
        await db.delete(conn)
        await db.flush()


async def ensure_lead_source(db: AsyncSession) -> CaptureSource:
    """Fonte de captura dos leads do Lead Ads (criada na primeira conexão; regras editáveis)."""
    source = await db.scalar(select(CaptureSource).where(CaptureSource.slug == LEAD_SOURCE_SLUG))
    if source is None:
        from app.modules.capture.schemas import SourceIn

        source, _ = await capture_service.create_source(
            db, SourceIn(name="Meta Lead Ads", slug=LEAD_SOURCE_SLUG, tag_names=["Meta Ads"])
        )
    return source


# --- Sincronização ------------------------------------------------------------------------


async def _upsert(db: AsyncSession, model: Any, external_id: str, values: dict[str, Any]) -> Any:
    row = await db.scalar(select(model).where(model.external_id == external_id))
    if row is None:
        row = model(external_id=external_id, **values)
        db.add(row)
    else:
        for key, value in values.items():
            setattr(row, key, value)
    return row


async def sync(
    db: AsyncSession,
    *,
    days: int | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict[str, int]:
    """Copia campanhas, conjuntos, anúncios e métricas diárias (idempotente)."""
    conn = await require_connection(db, ads=True)
    account = conn.ad_account_id
    assert account is not None  # noqa: S101 (garantido por require_connection)
    now = datetime.now(UTC)
    days = days or get_settings().meta_insights_days
    counts = {"campaigns": 0, "adsets": 0, "ads": 0, "insight_days": 0}
    try:
        async with client_for(conn, transport) as client:
            async for c in client.paginate(
                f"{account}/campaigns", {"fields": CAMPAIGN_FIELDS, "limit": 200}
            ):
                await _upsert(
                    db,
                    MetaCampaign,
                    c["id"],
                    {
                        "ad_account_id": account,
                        "name": c.get("name") or c["id"],
                        "objective": c.get("objective"),
                        "status": c.get("status"),
                        "effective_status": c.get("effective_status"),
                        "daily_budget": from_minor(c.get("daily_budget")),
                        "lifetime_budget": from_minor(c.get("lifetime_budget")),
                        "start_time": parse_time(c.get("start_time")),
                        "stop_time": parse_time(c.get("stop_time")),
                        "created_time": parse_time(c.get("created_time")),
                        "raw": c,
                        "synced_at": now,
                    },
                )
                counts["campaigns"] += 1
            async for s in client.paginate(
                f"{account}/adsets", {"fields": ADSET_FIELDS, "limit": 200}
            ):
                await _upsert(
                    db,
                    MetaAdSet,
                    s["id"],
                    {
                        "campaign_external_id": s.get("campaign_id") or "",
                        "name": s.get("name") or s["id"],
                        "status": s.get("status"),
                        "effective_status": s.get("effective_status"),
                        "daily_budget": from_minor(s.get("daily_budget")),
                        "lifetime_budget": from_minor(s.get("lifetime_budget")),
                        "optimization_goal": s.get("optimization_goal"),
                        "targeting": s.get("targeting") or {},
                        "start_time": parse_time(s.get("start_time")),
                        "end_time": parse_time(s.get("end_time")),
                        "raw": s,
                        "synced_at": now,
                    },
                )
                counts["adsets"] += 1
            async for a in client.paginate(f"{account}/ads", {"fields": AD_FIELDS, "limit": 200}):
                creative = a.get("creative") or {}
                await _upsert(
                    db,
                    MetaAd,
                    a["id"],
                    {
                        "adset_external_id": a.get("adset_id") or "",
                        "campaign_external_id": a.get("campaign_id") or "",
                        "name": a.get("name") or a["id"],
                        "status": a.get("status"),
                        "effective_status": a.get("effective_status"),
                        "creative_id": creative.get("id"),
                        "thumbnail_url": creative.get("thumbnail_url"),
                        "raw": a,
                        "synced_at": now,
                    },
                )
                counts["ads"] += 1

            until = today_local()
            since = until - timedelta(days=days - 1)
            async for row in client.paginate(
                f"{account}/insights",
                {
                    "level": "campaign",
                    "fields": INSIGHT_FIELDS,
                    "time_increment": 1,
                    "time_range": {"since": since.isoformat(), "until": until.isoformat()},
                    "limit": 500,
                },
            ):
                await _store_insight(db, row)
                counts["insight_days"] += 1
    except MetaError as exc:
        conn.status, conn.last_error = "error", exc.message
        await db.flush()
        raise
    conn.status, conn.last_error, conn.last_sync_at = "connected", None, now
    await db.flush()
    return counts


async def _store_insight(db: AsyncSession, row: dict[str, Any]) -> None:
    day = date.fromisoformat(row["date_start"])
    campaign_id = str(row.get("campaign_id") or "")
    actions = row.get("actions") or []
    values = {
        "spend": q(Decimal(str(row.get("spend") or 0))),
        "impressions": int(row.get("impressions") or 0),
        "reach": int(row.get("reach") or 0),
        "clicks": int(row.get("clicks") or 0),
        "link_clicks": int(row.get("inline_link_clicks") or 0),
        # Os tipos de "lead" se sobrepõem; usamos o maior para não contar duas vezes.
        "leads": max(action_value(actions, k) for k in LEAD_ACTIONS),
        "messages": action_value(actions, MESSAGE_ACTION),
        "frequency": float(row["frequency"]) if row.get("frequency") else None,
        "actions": {a.get("action_type"): a.get("value") for a in actions},
    }
    found = await db.scalar(
        select(MetaInsightDaily).where(
            MetaInsightDaily.day == day, MetaInsightDaily.campaign_external_id == campaign_id
        )
    )
    if found is None:
        db.add(MetaInsightDaily(day=day, campaign_external_id=campaign_id, **values))
    else:
        for key, value in values.items():
            setattr(found, key, value)
    await db.flush()


# --- Painel -------------------------------------------------------------------------------


def _ratio(a: Decimal | int, b: Decimal | int) -> Decimal | None:
    return q(Decimal(a) / Decimal(b)) if b else None


def _opp_value(opp: Opportunity) -> Decimal:
    return (opp.value or Decimal(0)) + (opp.mrr or Decimal(0)) * 12


async def summary(db: AsyncSession, date_from: date, date_to: date) -> dict[str, Any]:
    """Métricas da Meta no período + atribuição pelo CRM (leads, ganhos, CAC, ROAS).

    Na conta de um cliente só entram os números da Meta: o funil do CRM é da Integradata.
    """
    conn = await get_connection(db)
    account = await accounts.current_account(db)
    rows = list(
        (
            await db.execute(
                select(MetaInsightDaily).where(
                    MetaInsightDaily.day >= date_from,
                    MetaInsightDaily.day <= date_to,
                    MetaInsightDaily.campaign_external_id.in_(campaign_ids(conn)),
                )
            )
        ).scalars()
    )
    campaigns = {
        c.external_id: c
        for c in (
            await db.execute(
                select(MetaCampaign).where(
                    MetaCampaign.ad_account_id == (conn.ad_account_id if conn else None)
                )
            )
        ).scalars()
    }

    def empty() -> dict[str, Any]:
        return {
            "spend": Decimal(0),
            "impressions": 0,
            "reach": 0,
            "clicks": 0,
            "link_clicks": 0,
            "leads": 0,
            "messages": 0,
        }

    total = empty()
    by_day: dict[date, dict[str, Any]] = defaultdict(empty)
    by_campaign: dict[str, dict[str, Any]] = defaultdict(empty)
    for r in rows:
        for bucket in (total, by_day[r.day], by_campaign[r.campaign_external_id]):
            bucket["spend"] += r.spend
            for key in ("impressions", "reach", "clicks", "link_clicks", "leads", "messages"):
                bucket[key] += getattr(r, key)

    # Atribuição: capturas do período vindas da Meta (Lead Ads, utm_id da campanha ou utm_source).
    tz = business_tz()
    # Em UTC: ver a nota em dashboard/reports.py (_start).
    start = datetime.combine(date_from, time.min, tzinfo=tz).astimezone(UTC)
    end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
    events = (
        list(
            (
                await db.execute(
                    select(CaptureEvent).where(
                        CaptureEvent.created_at >= start,
                        CaptureEvent.created_at < end,
                        CaptureEvent.status.in_(("created", "updated")),
                    )
                )
            ).scalars()
        )
        if account.is_house
        else []
    )
    names = {c.name.casefold(): ext for ext, c in campaigns.items()}
    crm_by_campaign: dict[str, set[uuid.UUID]] = defaultdict(set)
    crm_contacts: set[uuid.UUID] = set()
    for e in events:
        tracking = e.tracking or {}
        source = str(tracking.get("utm_source") or "").casefold()
        campaign_ext = str(tracking.get("utm_id") or "") or names.get(
            str(tracking.get("utm_campaign") or "").casefold(), ""
        )
        from_meta = e.source_slug == LEAD_SOURCE_SLUG or source in META_SOURCES or campaign_ext
        if not from_meta or e.contact_id is None:
            continue
        crm_contacts.add(e.contact_id)
        if campaign_ext:
            crm_by_campaign[campaign_ext].add(e.contact_id)

    won_by_contact: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    opps_by_contact: dict[uuid.UUID, int] = defaultdict(int)
    if crm_contacts:
        for o in (
            await db.execute(
                select(Opportunity).where(
                    Opportunity.contact_id.in_(crm_contacts), Opportunity.deleted_at.is_(None)
                )
            )
        ).scalars():
            assert o.contact_id is not None  # noqa: S101
            opps_by_contact[o.contact_id] += 1
            if o.status == "won":
                won_by_contact[o.contact_id] += _opp_value(o)

    def crm(contacts: set[uuid.UUID], spend: Decimal) -> dict[str, Any]:
        won_contacts = [c for c in contacts if c in won_by_contact]
        revenue = q(sum((won_by_contact[c] for c in contacts), Decimal(0)))
        return {
            "leads": len(contacts),
            "opportunities": sum(opps_by_contact[c] for c in contacts),
            "won": len(won_contacts),
            "revenue": revenue,
            "cpl": _ratio(spend, len(contacts)),
            "cac": _ratio(spend, len(won_contacts)),
            "roas": (q(revenue / spend) if spend else None),
        }

    def metrics(m: dict[str, Any]) -> dict[str, Any]:
        spend = q(m["spend"])
        return {
            **m,
            "spend": spend,
            "ctr": round(m["link_clicks"] * 100 / m["impressions"], 2)
            if m["impressions"]
            else None,
            "cpc": _ratio(spend, m["link_clicks"]),
            "cpm": q(spend * 1000 / m["impressions"]) if m["impressions"] else None,
            "cost_per_lead": _ratio(spend, m["leads"]),
        }

    campaign_rows = []
    for ext in set(by_campaign) | set(crm_by_campaign):
        c = campaigns.get(ext)
        m = metrics(by_campaign[ext])
        campaign_rows.append(
            {
                "external_id": ext,
                "name": c.name if c else ext,
                "status": c.effective_status if c else None,
                "objective": c.objective if c else None,
                **m,
                "crm": crm(crm_by_campaign.get(ext, set()), m["spend"]),
            }
        )
    campaign_rows.sort(key=lambda r: (-r["spend"], r["name"]))

    days = []
    d = date_from
    while d <= date_to:
        m = by_day.get(d) or empty()
        days.append({"day": d, "spend": q(m["spend"]), "leads": m["leads"], "clicks": m["clicks"]})
        d += timedelta(days=1)

    total_metrics = metrics(total)
    return {
        "date_from": date_from,
        "date_to": date_to,
        "totals": total_metrics,
        "crm": crm(crm_contacts, total_metrics["spend"]),
        "days": days,
        "campaigns": campaign_rows,
    }


# --- Lead Ads (webhook) -------------------------------------------------------------------


def check_signature(app_secret: str, body: bytes, header: str | None) -> bool:
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def lead_payload(lead: dict[str, Any]) -> dict[str, Any]:
    """Converte o `field_data` do Lead Ads no formato que a captura entende."""
    fields = {
        str(f.get("name") or "").casefold(): ", ".join(str(v) for v in f.get("values") or [])
        for f in lead.get("field_data") or []
    }
    name = fields.pop("full_name", "") or " ".join(
        x for x in (fields.pop("first_name", ""), fields.pop("last_name", "")) if x
    )
    known = {
        "email": fields.pop("email", ""),
        "phone": fields.pop("phone_number", "") or fields.pop("phone", ""),
        "company": fields.pop("company_name", ""),
        "city": fields.pop("city", ""),
        "state": fields.pop("state", ""),
    }
    # Perguntas personalizadas do formulário viram a mensagem do lead.
    extra = "\n".join(f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in fields.items() if v)
    platform = str(lead.get("platform") or "facebook").casefold()
    payload: dict[str, Any] = {
        "name": name or "Lead do Facebook",
        **{k: v for k, v in known.items() if v},
        "message": extra or None,
        "utm_source": "instagram" if platform in ("ig", "instagram") else "facebook",
        "utm_medium": "paid",
        "utm_campaign": lead.get("campaign_name"),
        "utm_content": lead.get("ad_name"),
        "utm_id": lead.get("campaign_id"),
        "external_id": f"meta:{lead.get('id')}",
    }
    return {k: v for k, v in payload.items() if v}


LEAD_FIELDS = (
    "id,created_time,field_data,ad_id,ad_name,adset_id,campaign_id,campaign_name,form_id,platform"
)


async def handle_leadgen(
    db: AsyncSession,
    change: dict[str, Any],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaLeadEvent:
    """Baixa o lead na Meta e entrega para a captura. Idempotente pelo `leadgen_id`.

    A conta é a dona da Página do lead (`page_id`). Lead de cliente não vira contato da
    Integradata: fica guardado no evento (`data`) e sai no evento `marketing.client_lead`.
    """
    leadgen_id = str(change.get("leadgen_id") or "")
    if not leadgen_id:
        raise AppError(400, "invalid_payload", "Webhook sem leadgen_id.")
    page_id = str(change.get("page_id") or "")
    owner = (
        await db.scalar(select(MetaConnection).where(MetaConnection.page_id == page_id))
        if page_id
        else None
    )
    if owner is not None:
        with accounts.use_account(owner.account_id):
            return await _handle_leadgen(db, change, leadgen_id, transport=transport)
    return await _handle_leadgen(db, change, leadgen_id, transport=transport)


async def _handle_leadgen(
    db: AsyncSession,
    change: dict[str, Any],
    leadgen_id: str,
    *,
    transport: httpx.AsyncBaseTransport | None,
) -> MetaLeadEvent:
    account = await accounts.current_account(db)
    event = await db.scalar(select(MetaLeadEvent).where(MetaLeadEvent.leadgen_id == leadgen_id))
    if event is not None and event.status == "done":
        return event
    if event is None:
        event = MetaLeadEvent(
            account_id=account.id,
            leadgen_id=leadgen_id,
            form_id=str(change.get("form_id") or "") or None,
            ad_id=str(change.get("ad_id") or "") or None,
            status="pending",
        )
        db.add(event)
        await db.commit()

    conn = await require_connection(db)
    token = decrypt(conn.page_token_enc) if conn.page_token_enc else None
    try:
        async with client_for(conn, transport) as client:
            lead = await client.get(leadgen_id, {"fields": LEAD_FIELDS}, token=token)
    except AppError as exc:
        event.status, event.error = "error", exc.message
        await db.commit()
        raise

    event.campaign_external_id = lead.get("campaign_id")
    if not account.is_house:
        return await _client_lead(db, event, lead, account.id, account.name)
    source = await ensure_lead_source(db)
    payload = lead_payload(lead)
    event_id = event.id
    try:
        captured, _ = await capture_service.ingest(
            db, source, payload, idempotency_key=payload["external_id"], ip=None
        )
    except AppError as exc:
        event = await db.get(MetaLeadEvent, event_id) or event
        event.status, event.error = "error", exc.message
        await db.commit()
        return event
    event = await db.get(MetaLeadEvent, event_id) or event
    event.status, event.error, event.capture_event_id = "done", None, captured.id
    await db.commit()
    return event


async def _client_lead(
    db: AsyncSession,
    event: MetaLeadEvent,
    lead: dict[str, Any],
    account_id: uuid.UUID,
    account_name: str,
) -> MetaLeadEvent:
    """Lead de cliente: guarda os dados e avisa o n8n (para repassar ao cliente)."""
    from app.modules.webhooks.service import emit_event

    data = lead_payload(lead)
    data["created_time"] = lead.get("created_time")
    data["form_id"] = lead.get("form_id")
    data["ad_id"] = lead.get("ad_id")
    event.data = data
    event.status, event.error = "done", None
    await emit_event(
        db,
        "marketing.client_lead",
        {
            "account": {"id": str(account_id), "name": account_name},
            "leadgen_id": event.leadgen_id,
            "campaign_id": event.campaign_external_id,
            "lead": data,
        },
    )
    await db.commit()
    return event
