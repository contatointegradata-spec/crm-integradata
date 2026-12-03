"""Campanhas: assistente de criação, ativar/pausar e orçamento.

O assistente traduz perguntas simples para a hierarquia da Meta
(campanha → conjunto de anúncios → criativo → anúncio). Regras (ADR-037):
- Tudo nasce **PAUSADO**. Ativar é uma ação separada e auditada.
- Orçamento no conjunto (sem orçamento de campanha), em centavos da moeda da conta.
- Se uma etapa falhar, apagamos o que já foi criado (do fim para o começo).
- Público: Advantage+ audience ligado (`targeting_automation.advantage_audience=1`,
  obrigatório explicitar desde a v23); idade vira sugestão (`age_range`).

Combinações objetivo → conjunto (docs da Meta, v27.0):
- whatsapp: OUTCOME_ENGAGEMENT, CONVERSATIONS, destination_type WHATSAPP, promoted_object.page_id
- leads:    OUTCOME_LEADS, LEAD_GENERATION, destination_type ON_AD, promoted_object.page_id,
            CTA SIGN_UP com lead_gen_form_id (formulário instantâneo da Página)
- traffic:  OUTCOME_TRAFFIC, LINK_CLICKS, destination_type WEBSITE
- awareness: OUTCOME_AWARENESS, REACH
- page_likes: OUTCOME_ENGAGEMENT, PAGE_LIKES, destination_type ON_PAGE, promoted_object.page_id,
            CTA LIKE_PAGE. Só existe no Facebook.
- messenger: OUTCOME_ENGAGEMENT, CONVERSATIONS, destination_type MESSENGER, CTA MESSAGE_PAGE.
- instagram_direct: OUTCOME_ENGAGEMENT, CONVERSATIONS, destination_type INSTAGRAM_DIRECT,
            CTA INSTAGRAM_MESSAGE. Só no Instagram (precisa do Instagram ligado à Página).
- instagram_profile: OUTCOME_TRAFFIC, VISIT_INSTAGRAM_PROFILE, destination_type
            INSTAGRAM_PROFILE. Só no Instagram.
- post_engagement ("turbinar"): OUTCOME_ENGAGEMENT, POST_ENGAGEMENT, destination_type ON_POST;
            o criativo é uma publicação já feita na Página (`object_story_id`), sem imagem nova.
- video_views/vendas/app não estão no assistente: pedem vídeo, pixel ou app (use o Gerenciador).

Quando o Instagram está ligado à Página, o criativo leva `instagram_user_id` (v22+) para o
anúncio aparecer como o perfil da empresa no Instagram.
"""

import base64
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.crypto import decrypt
from app.core.errors import AppError
from app.modules.marketing import media as media_service
from app.modules.marketing.meta.client import MetaClient, MetaError
from app.modules.marketing.models import (
    MediaAsset,
    MetaAd,
    MetaAdSet,
    MetaCampaign,
    MetaConnection,
    MetaInsightDaily,
)
from app.modules.marketing.service import (
    client_for,
    parse_time,
    require_connection,
    to_minor,
)

logger = logging.getLogger("app.marketing.campaigns")

GOALS: dict[str, dict[str, Any]] = {
    "whatsapp": {
        "objective": "OUTCOME_ENGAGEMENT",
        "optimization_goal": "CONVERSATIONS",
        "destination_type": "WHATSAPP",
        "cta": "WHATSAPP_MESSAGE",
    },
    "leads": {
        "objective": "OUTCOME_LEADS",
        "optimization_goal": "LEAD_GENERATION",
        "destination_type": "ON_AD",
        "cta": "SIGN_UP",
    },
    "traffic": {
        "objective": "OUTCOME_TRAFFIC",
        "optimization_goal": "LINK_CLICKS",
        "destination_type": "WEBSITE",
        "cta": "LEARN_MORE",
    },
    "awareness": {
        "objective": "OUTCOME_AWARENESS",
        "optimization_goal": "REACH",
        "destination_type": None,
        "cta": "LEARN_MORE",
    },
    "page_likes": {
        "objective": "OUTCOME_ENGAGEMENT",
        "optimization_goal": "PAGE_LIKES",
        "destination_type": "ON_PAGE",
        "cta": "LIKE_PAGE",
        "platforms": ["facebook"],
    },
    "messenger": {
        "objective": "OUTCOME_ENGAGEMENT",
        "optimization_goal": "CONVERSATIONS",
        "destination_type": "MESSENGER",
        "cta": "MESSAGE_PAGE",
        "platforms": ["facebook"],
    },
    "instagram_direct": {
        "objective": "OUTCOME_ENGAGEMENT",
        "optimization_goal": "CONVERSATIONS",
        "destination_type": "INSTAGRAM_DIRECT",
        "cta": "INSTAGRAM_MESSAGE",
        "platforms": ["instagram"],
    },
    "instagram_profile": {
        "objective": "OUTCOME_TRAFFIC",
        "optimization_goal": "VISIT_INSTAGRAM_PROFILE",
        "destination_type": "INSTAGRAM_PROFILE",
        "cta": "VIEW_INSTAGRAM_PROFILE",
        "platforms": ["instagram"],
    },
    "post_engagement": {
        "objective": "OUTCOME_ENGAGEMENT",
        "optimization_goal": "POST_ENGAGEMENT",
        "destination_type": "ON_POST",
        "cta": None,
    },
}
# Objetivos que precisam dizer à Meta qual Página promover.
PAGE_GOALS = ("whatsapp", "leads", "page_likes", "messenger", "instagram_direct")
# Objetivos que só funcionam com o Instagram ligado à Página.
IG_GOALS = ("instagram_direct", "instagram_profile")
MIN_DAILY_BUDGET = Decimal("6.00")  # piso prático em BRL para não ser recusado pela Meta
WHATSAPP_LINK = "https://api.whatsapp.com/send"


# --- Consulta ------------------------------------------------------------------------------


async def list_campaigns(db: AsyncSession, days: int = 30) -> list[dict[str, Any]]:
    since = today_local() - timedelta(days=days - 1)
    spend_rows = (
        await db.execute(
            select(
                MetaInsightDaily.campaign_external_id,
                func.sum(MetaInsightDaily.spend),
                func.sum(MetaInsightDaily.impressions),
                func.sum(MetaInsightDaily.link_clicks),
                func.sum(MetaInsightDaily.leads),
                func.sum(MetaInsightDaily.messages),
            )
            .where(MetaInsightDaily.day >= since)
            .group_by(MetaInsightDaily.campaign_external_id)
        )
    ).all()
    stats = {r[0]: r[1:] for r in spend_rows}
    adset_counts = dict(
        (
            await db.execute(
                select(MetaAdSet.campaign_external_id, func.count()).group_by(
                    MetaAdSet.campaign_external_id
                )
            )
        )
        .tuples()
        .all()
    )
    ad_counts = dict(
        (
            await db.execute(
                select(MetaAd.campaign_external_id, func.count()).group_by(
                    MetaAd.campaign_external_id
                )
            )
        )
        .tuples()
        .all()
    )
    out = []
    for c in (
        await db.execute(
            select(MetaCampaign).order_by(MetaCampaign.created_time.desc().nulls_last())
        )
    ).scalars():
        s = stats.get(c.external_id, (0, 0, 0, 0, 0))
        out.append(
            {
                "campaign": c,
                "adsets": adset_counts.get(c.external_id, 0),
                "ads": ad_counts.get(c.external_id, 0),
                "spend": Decimal(s[0] or 0),
                "impressions": int(s[1] or 0),
                "link_clicks": int(s[2] or 0),
                "leads": int(s[3] or 0),
                "messages": int(s[4] or 0),
            }
        )
    return out


async def get_campaign(db: AsyncSession, external_id: str) -> MetaCampaign:
    found = await db.scalar(select(MetaCampaign).where(MetaCampaign.external_id == external_id))
    if found is None:
        raise AppError(404, "not_found", "Campanha não encontrada (sincronize com a Meta).")
    return found


async def children(
    db: AsyncSession, campaign: MetaCampaign
) -> tuple[list[MetaAdSet], list[MetaAd]]:
    adsets = list(
        (
            await db.execute(
                select(MetaAdSet).where(MetaAdSet.campaign_external_id == campaign.external_id)
            )
        ).scalars()
    )
    ads = list(
        (
            await db.execute(
                select(MetaAd).where(MetaAd.campaign_external_id == campaign.external_id)
            )
        ).scalars()
    )
    return adsets, ads


# --- Ativar / pausar / orçamento ------------------------------------------------------------


async def set_status(
    db: AsyncSession,
    campaign: MetaCampaign,
    status: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaCampaign:
    conn = await require_connection(db, ads=True)
    async with client_for(conn, transport) as client:
        await client.post(campaign.external_id, {"status": status})
        fresh = await client.get(campaign.external_id, {"fields": "status,effective_status"})
    campaign.status = fresh.get("status", status)
    campaign.effective_status = fresh.get("effective_status", status)
    await db.flush()
    return campaign


async def set_adset_budget(
    db: AsyncSession,
    adset: MetaAdSet,
    daily_budget: Decimal,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaAdSet:
    if daily_budget < MIN_DAILY_BUDGET:
        raise AppError(422, "budget_too_low", f"Orçamento diário mínimo: R$ {MIN_DAILY_BUDGET}.")
    conn = await require_connection(db, ads=True)
    try:
        async with client_for(conn, transport) as client:
            await client.post(adset.external_id, {"daily_budget": to_minor(daily_budget)})
    except MetaError as exc:
        if exc.meta.get("subcode") == 1487632:
            raise AppError(
                429,
                "budget_change_limit",
                "A Meta só deixa mudar o orçamento de um conjunto 4 vezes por hora.",
            ) from exc
        raise
    adset.daily_budget = daily_budget
    await db.flush()
    return adset


async def get_adset(db: AsyncSession, external_id: str) -> MetaAdSet:
    found = await db.scalar(select(MetaAdSet).where(MetaAdSet.external_id == external_id))
    if found is None:
        raise AppError(404, "not_found", "Conjunto de anúncios não encontrado.")
    return found


# --- Apoio ao assistente ------------------------------------------------------------------


async def search_cities(
    db: AsyncSession, q: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> list[dict[str, Any]]:
    conn = await require_connection(db, ads=True)
    async with client_for(conn, transport) as client:
        res = await client.get(
            "search",
            {
                "type": "adgeolocation",
                "location_types": ["city"],
                "q": q,
                "country_code": "BR",
                "limit": 10,
            },
        )
    return [
        {"key": c["key"], "name": c.get("name"), "region": c.get("region")}
        for c in res.get("data", [])
    ]


async def lead_forms(
    db: AsyncSession, *, transport: httpx.AsyncBaseTransport | None = None
) -> list[dict[str, Any]]:
    conn = await require_connection(db)
    if not conn.page_id or not conn.page_token_enc:
        return []
    async with client_for(conn, transport) as client:
        return [
            {"id": f["id"], "name": f.get("name"), "status": f.get("status")}
            async for f in client.paginate(
                f"{conn.page_id}/leadgen_forms",
                {"fields": "id,name,status"},
                token=decrypt(conn.page_token_enc),
            )
            if f.get("status") in (None, "ACTIVE")
        ]


# --- Assistente ---------------------------------------------------------------------------


def targeting(spec: dict[str, Any]) -> dict[str, Any]:
    cities = spec.get("cities") or []
    geo: dict[str, Any] = (
        {
            "cities": [
                {
                    "key": str(c["key"]),
                    "radius": int(c.get("radius_km") or 15),
                    "distance_unit": "kilometer",
                }
                for c in cities
            ],
            "location_types": ["home", "recent"],
        }
        if cities
        else {"countries": ["BR"]}
    )
    out: dict[str, Any] = {
        "geo_locations": geo,
        # Advantage+ audience: a Meta pode ampliar além da idade sugerida para achar resultado.
        "targeting_automation": {"advantage_audience": 1},
    }
    age_min, age_max = int(spec.get("age_min") or 18), int(spec.get("age_max") or 65)
    if (age_min, age_max) != (18, 65):
        out["age_range"] = [max(18, age_min), min(65, age_max)]
    platforms = platforms_for(spec)
    if set(platforms) != {"facebook", "instagram"}:
        # Só um canal: posicionamentos manuais. Os dois: Advantage+ (a Meta distribui).
        out["publisher_platforms"] = list(platforms)
    return out


def platforms_for(spec: dict[str, Any]) -> list[str]:
    """Posicionamentos: alguns objetivos só existem num canal (ex.: curtida só no Facebook)."""
    fixed = GOALS.get(spec.get("goal", ""), {}).get("platforms")
    return list(fixed or spec.get("platforms") or ["facebook", "instagram"])


def creative_spec(
    spec: dict[str, Any], conn: MetaConnection, image_hash: str | None
) -> dict[str, Any]:
    """`object_story_spec` do anúncio (imagem + texto + botão), conforme o objetivo."""
    goal = GOALS[spec["goal"]]
    page_url = f"https://www.facebook.com/{conn.page_id}"
    link = spec.get("link") or ""
    if spec["goal"] == "whatsapp":
        link = WHATSAPP_LINK
        cta: dict[str, Any] = {"type": "WHATSAPP_MESSAGE", "value": {"app_destination": "WHATSAPP"}}
    elif spec["goal"] == "leads":
        link = link or page_url
        cta = {"type": "SIGN_UP", "value": {"lead_gen_form_id": spec["lead_form_id"]}}
    elif spec["goal"] == "page_likes":
        link = page_url
        cta = {"type": "LIKE_PAGE", "value": {"page": conn.page_id}}
    elif spec["goal"] == "messenger":
        link = page_url
        cta = {"type": "MESSAGE_PAGE", "value": {"app_destination": "MESSENGER"}}
    elif spec["goal"] == "instagram_direct":
        link = f"https://www.instagram.com/{conn.ig_username or ''}"
        cta = {"type": "INSTAGRAM_MESSAGE", "value": {"app_destination": "INSTAGRAM_DIRECT"}}
    elif spec["goal"] == "instagram_profile":
        link = f"https://www.instagram.com/{conn.ig_username or ''}"
        cta = {"type": "VIEW_INSTAGRAM_PROFILE", "value": {"link": link}}
    else:
        cta = {"type": spec.get("cta") or goal["cta"], "value": {"link": link}}
    link_data: dict[str, Any] = {
        "link": link,
        "message": spec.get("primary_text") or "",
        "call_to_action": cta,
    }
    if image_hash:
        link_data["image_hash"] = image_hash
    if spec.get("headline"):
        link_data["name"] = spec["headline"]
    if spec.get("description"):
        link_data["description"] = spec["description"]
    story: dict[str, Any] = {"page_id": conn.page_id, "link_data": link_data}
    if conn.ig_user_id and "instagram" in platforms_for(spec):
        story["instagram_user_id"] = conn.ig_user_id
    return story


def creative_params(
    spec: dict[str, Any], conn: MetaConnection, image_hash: str | None
) -> dict[str, Any]:
    """Turbinar usa a publicação existente; os demais montam o anúncio do zero."""
    if spec["goal"] == "post_engagement":
        params: dict[str, Any] = {"object_story_id": spec["object_story_id"]}
        if conn.ig_user_id and "instagram" in platforms_for(spec):
            params["instagram_user_id"] = conn.ig_user_id
        return params
    return {"object_story_spec": creative_spec(spec, conn, image_hash)}


def validate_spec(spec: dict[str, Any], conn: MetaConnection) -> None:
    if spec["goal"] not in GOALS:
        raise AppError(422, "invalid_goal", "Objetivo inválido.")
    if not conn.page_id:
        raise AppError(409, "no_page", "Escolha a Página do Facebook em Integrações.")
    if spec["goal"] in ("traffic", "awareness") and not spec.get("link"):
        raise AppError(422, "link_required", "Informe o link de destino (seu site).")
    if spec["goal"] == "leads" and not spec.get("lead_form_id"):
        raise AppError(422, "form_required", "Escolha o formulário de cadastro (Lead Ads).")
    if spec["goal"] in IG_GOALS and not conn.ig_user_id:
        raise AppError(
            409, "no_instagram", "Ligue o Instagram à Página e salve a Página em Integrações."
        )
    if spec["goal"] == "post_engagement" and not spec.get("object_story_id"):
        raise AppError(422, "post_required", "Escolha a publicação que quer turbinar.")
    if spec["goal"] != "post_engagement" and not spec.get("primary_text"):
        raise AppError(422, "text_required", "Escreva o texto do anúncio.")
    if Decimal(str(spec["daily_budget"])) < MIN_DAILY_BUDGET:
        raise AppError(422, "budget_too_low", f"Orçamento diário mínimo: R$ {MIN_DAILY_BUDGET}.")


async def _image_hash(client: MetaClient, conn: MetaConnection, asset: MediaAsset) -> str:
    if asset.ad_image_hash:
        return asset.ad_image_hash
    data = media_service.file_path(asset).read_bytes()
    res = await client.post(
        f"{conn.ad_account_id}/adimages", {"bytes": base64.b64encode(data).decode()}
    )
    images = res.get("images") or {}
    first: dict[str, Any] = next(iter(images.values()), {})
    if not first.get("hash"):
        raise AppError(502, "meta_image", "A Meta não devolveu o hash da imagem.")
    asset.ad_image_hash = first["hash"]
    return asset.ad_image_hash


async def preview(
    db: AsyncSession,
    spec: dict[str, Any],
    asset: MediaAsset | None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[dict[str, str]]:
    """Prévia oficial da Meta (HTML em iframe) para feed do Facebook e do Instagram."""
    conn = await require_connection(db, ads=True)
    validate_spec(spec, conn)
    out = []
    async with client_for(conn, transport) as client:
        image_hash = await _image_hash(client, conn, asset) if asset else None
        creative = creative_params(spec, conn, image_hash)
        platforms = platforms_for(spec)
        formats = []
        if "facebook" in platforms:
            formats.append(("MOBILE_FEED_STANDARD", "Feed do Facebook"))
        if "instagram" in platforms:
            formats.append(("INSTAGRAM_STANDARD", "Feed do Instagram"))
        for fmt, label in formats:
            try:
                res = await client.get(
                    f"{conn.ad_account_id}/generatepreviews",
                    {"creative": creative, "ad_format": fmt},
                )
                body = (res.get("data") or [{}])[0].get("body")
                if body:
                    out.append({"format": fmt, "label": label, "html": body})
            except MetaError as exc:
                out.append({"format": fmt, "label": label, "error": exc.message})
    await db.flush()
    return out


async def create_from_wizard(
    db: AsyncSession,
    spec: dict[str, Any],
    asset: MediaAsset | None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaCampaign:
    conn = await require_connection(db, ads=True)
    validate_spec(spec, conn)
    goal = GOALS[spec["goal"]]
    account = conn.ad_account_id
    created: list[str] = []
    async with client_for(conn, transport) as client:
        try:
            image_hash = await _image_hash(client, conn, asset) if asset else None
            campaign = await client.post(
                f"{account}/campaigns",
                {
                    "name": spec["name"],
                    "objective": goal["objective"],
                    "status": "PAUSED",
                    "special_ad_categories": [],
                    "buying_type": "AUCTION",
                    "is_adset_budget_sharing_enabled": False,
                },
            )
            created.append(campaign["id"])
            adset_params: dict[str, Any] = {
                "name": f"{spec['name']} · Público",
                "campaign_id": campaign["id"],
                "daily_budget": to_minor(Decimal(str(spec["daily_budget"]))),
                "billing_event": "IMPRESSIONS",
                "optimization_goal": goal["optimization_goal"],
                "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
                "targeting": targeting(spec),
                "status": "PAUSED",
            }
            if goal["destination_type"]:
                adset_params["destination_type"] = goal["destination_type"]
            if spec["goal"] in PAGE_GOALS:
                adset_params["promoted_object"] = {"page_id": conn.page_id}
            if spec.get("start_time"):
                adset_params["start_time"] = spec["start_time"]
            if spec.get("end_time"):
                adset_params["end_time"] = spec["end_time"]
            adset = await client.post(f"{account}/adsets", adset_params)
            created.append(adset["id"])
            creative = await client.post(
                f"{account}/adcreatives",
                {
                    "name": f"{spec['name']} · Criativo",
                    **creative_params(spec, conn, image_hash),
                },
            )
            created.append(creative["id"])
            ad = await client.post(
                f"{account}/ads",
                {
                    "name": f"{spec['name']} · Anúncio",
                    "adset_id": adset["id"],
                    "creative": {"creative_id": creative["id"]},
                    "status": "PAUSED",
                },
            )
            created.append(ad["id"])
        except AppError:
            # Desfaz na ordem inversa; se algo não apagar, fica pausado (não gasta).
            for object_id in reversed(created):
                try:
                    await client.delete(object_id)
                except AppError:
                    logger.warning("não consegui desfazer objeto da Meta", extra={"id": object_id})
            raise

    now = datetime.now(UTC)
    row = MetaCampaign(
        external_id=campaign["id"],
        ad_account_id=account or "",
        name=spec["name"],
        objective=goal["objective"],
        status="PAUSED",
        effective_status="PAUSED",
        created_time=now,
        created_in_crm=True,
        raw={"wizard": {k: v for k, v in spec.items() if k != "primary_text"}},
        synced_at=now,
    )
    db.add(row)
    db.add(
        MetaAdSet(
            external_id=adset["id"],
            campaign_external_id=campaign["id"],
            name=adset_params["name"],
            status="PAUSED",
            effective_status="PAUSED",
            daily_budget=Decimal(str(spec["daily_budget"])),
            optimization_goal=goal["optimization_goal"],
            targeting=adset_params["targeting"],
            start_time=parse_time(spec.get("start_time")),
            end_time=parse_time(spec.get("end_time")),
            raw={},
            synced_at=now,
        )
    )
    db.add(
        MetaAd(
            external_id=ad["id"],
            adset_external_id=adset["id"],
            campaign_external_id=campaign["id"],
            name=f"{spec['name']} · Anúncio",
            status="PAUSED",
            effective_status="PAUSED",
            creative_id=creative["id"],
            thumbnail_url=media_service.public_url(asset) if asset else None,
            raw={},
            synced_at=now,
        )
    )
    await db.flush()
    return row
