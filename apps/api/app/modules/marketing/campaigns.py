"""Campanhas: assistente de criação, ativar/pausar e orçamento.

O assistente traduz perguntas simples para a hierarquia da Meta
(campanha → conjunto de anúncios → criativo → anúncio). Regras (ADR-037, ADR-051):
- Tudo nasce **PAUSADO**. Ativar é uma ação separada e auditada.
- Orçamento no conjunto (diário ou total do período), em centavos da moeda da conta.
- Se uma etapa falhar, apagamos o que já foi criado (do fim para o começo).
- Público: Advantage+ audience ligado por padrão (idade, interesses e públicos viram
  sugestão). Desligado = público exato (bom para remarketing).
- Posicionamentos: Advantage+ (a Meta distribui entre Facebook, Instagram, Messenger, Threads e
  Audience Network) ou manuais. Objetivos de uma rede só fixam a plataforma.

O catálogo objetivo → local → meta de desempenho fica em `goals.py`.
Criativos: imagem, carrossel (2 a 10 imagens), vídeo (com capa) ou publicação existente.
Quando o Instagram está ligado à Página, o criativo leva `instagram_user_id` (v22+) para o
anúncio aparecer como o perfil da empresa no Instagram.
"""

import asyncio
import base64
import hashlib
import html
import json
import logging
import re
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.crypto import decrypt
from app.core.errors import AppError
from app.modules.marketing import billing
from app.modules.marketing import media as media_service
from app.modules.marketing.goals import (
    GOALS,
    IG_GOALS,
    LINK_CTAS,
    PAGE_GOALS,
    PIXEL_EVENTS,
    VIDEO_OPTIMIZATIONS,
    cta_choices,
)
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
    campaign_ids,
    client_for,
    get_connection,
    parse_time,
    require_connection,
    to_minor,
)

logger = logging.getLogger("app.marketing.campaigns")

MIN_DAILY_BUDGET = Decimal("6.00")  # piso prático em BRL para não ser recusado pela Meta
WHATSAPP_LINK = "https://api.whatsapp.com/send"
# Espera o vídeo ficar pronto na Meta antes de criar o anúncio (tentativas x segundos).
VIDEO_POLL_TRIES = 12
VIDEO_POLL_DELAY = 5.0
PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")
__all__ = ["GOALS", "IG_GOALS", "PAGE_GOALS"]


# --- Consulta ------------------------------------------------------------------------------


async def list_campaigns(db: AsyncSession, days: int = 30) -> list[dict[str, Any]]:
    """Campanhas da conta de anúncios da conta de marketing atual (com números do período)."""
    since = today_local() - timedelta(days=days - 1)
    conn = await get_connection(db)
    ids = campaign_ids(conn)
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
            .where(MetaInsightDaily.day >= since, MetaInsightDaily.campaign_external_id.in_(ids))
            .group_by(MetaInsightDaily.campaign_external_id)
        )
    ).all()
    stats = {r[0]: r[1:] for r in spend_rows}
    adset_counts = dict(
        (
            await db.execute(
                select(MetaAdSet.campaign_external_id, func.count())
                .where(MetaAdSet.campaign_external_id.in_(ids))
                .group_by(MetaAdSet.campaign_external_id)
            )
        )
        .tuples()
        .all()
    )
    ad_counts = dict(
        (
            await db.execute(
                select(MetaAd.campaign_external_id, func.count())
                .where(MetaAd.campaign_external_id.in_(ids))
                .group_by(MetaAd.campaign_external_id)
            )
        )
        .tuples()
        .all()
    )
    out = []
    for c in (
        await db.execute(
            select(MetaCampaign)
            .where(MetaCampaign.external_id.in_(ids))
            .order_by(MetaCampaign.created_time.desc().nulls_last())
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
    conn = await get_connection(db)
    found = await db.scalar(
        select(MetaCampaign).where(
            MetaCampaign.external_id == external_id,
            MetaCampaign.external_id.in_(campaign_ids(conn)),
        )
    )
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


CHILD_FIELDS = "id,status,effective_status,issues_info"


def _issues(obj: dict[str, Any]) -> list[str]:
    """Problemas que a Meta aponta num objeto (issues_info e revisão do anúncio)."""
    out: list[str] = []
    for issue in obj.get("issues_info") or []:
        text = issue.get("error_summary") or issue.get("error_message")
        if text:
            out.append(str(text))
    feedback = obj.get("ad_review_feedback") or {}
    for group in feedback.values():
        if isinstance(group, dict):
            out.extend(str(v) for v in group.values() if v)
    return out


async def _activate_children(
    client: MetaClient, db: AsyncSession, campaign: MetaCampaign
) -> list[str]:
    """Liga conjuntos e anúncios pausados ao ativar a campanha.

    O assistente cria tudo pausado (campanha, conjunto e anúncio). Ativar só a campanha deixava
    o conjunto e o anúncio desligados e nada era veiculado. Regra: se nenhum filho está ativo,
    ligamos todos os pausados; se algum já está ativo, respeitamos quem foi pausado de propósito
    no Gerenciador de Anúncios. Devolve os problemas que a Meta apontar.
    """
    issues: list[str] = []
    edges: list[tuple[str, type[MetaAdSet] | type[MetaAd]]] = [
        ("adsets", MetaAdSet),
        ("ads", MetaAd),
    ]
    for edge, model in edges:
        fields = CHILD_FIELDS + (",ad_review_feedback" if edge == "ads" else "")
        listing = await client.get(
            f"{campaign.external_id}/{edge}", {"fields": fields, "limit": 100}
        )
        items = listing.get("data") or []
        if items and not any(i.get("status") == "ACTIVE" for i in items):
            for item in items:
                if item.get("status") == "PAUSED":
                    await client.post(item["id"], {"status": "ACTIVE"})
            listing = await client.get(
                f"{campaign.external_id}/{edge}", {"fields": fields, "limit": 100}
            )
            items = listing.get("data") or []
        for item in items:
            issues.extend(_issues(item))
            row: MetaAdSet | MetaAd | None = await db.scalar(
                select(model).where(model.external_id == item["id"])
            )
            if row is not None:
                row.status = item.get("status", row.status)
                row.effective_status = item.get("effective_status", row.effective_status)
    return issues


async def set_status(
    db: AsyncSession,
    campaign: MetaCampaign,
    status: str,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[str]:
    """Ativa/pausa a campanha. Ao ativar, liga também conjunto e anúncio (ver acima).

    Devolve a lista de problemas apontados pela Meta (vazia quando está tudo certo).
    """
    conn = await require_connection(db, ads=True)
    issues: list[str] = []
    async with client_for(conn, transport) as client:
        if status == "ACTIVE":
            # Sem forma de pagamento a Meta aceita o ACTIVE mas não veicula nada.
            await billing.require_ready(client, conn.ad_account_id or "")
        await client.post(campaign.external_id, {"status": status})
        if status == "ACTIVE":
            issues = await _activate_children(client, db, campaign)
        fresh = await client.get(
            campaign.external_id, {"fields": "status,effective_status,issues_info"}
        )
    issues = _issues(fresh) + issues
    campaign.status = fresh.get("status", status)
    campaign.effective_status = fresh.get("effective_status", status)
    await db.flush()
    # Sem repetir a mesma mensagem (campanha e anúncio costumam repetir o problema).
    return list(dict.fromkeys(issues))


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
    conn = await get_connection(db)
    found = await db.scalar(
        select(MetaAdSet).where(
            MetaAdSet.external_id == external_id,
            MetaAdSet.campaign_external_id.in_(campaign_ids(conn)),
        )
    )
    if found is None:
        raise AppError(404, "not_found", "Conjunto de anúncios não encontrado.")
    return found


# --- Onde o anúncio aparece (posicionamentos) ------------------------------------------------

PLATFORM_LABELS = {
    "facebook": "Facebook",
    "instagram": "Instagram",
    "messenger": "Messenger",
    "audience_network": "Audience Network",
    "threads": "Threads",
}
# Chaves do targeting que fixam redes/posições. Para voltar ao automático, todas saem.
_PLACEMENT_KEYS = (
    "publisher_platforms",
    "facebook_positions",
    "instagram_positions",
    "messenger_positions",
    "audience_network_positions",
    "threads_positions",
    "device_platforms",
)
# Destinos que só existem numa rede: a Meta recusa os outros posicionamentos.
_ONLY_ON = {
    "INSTAGRAM_DIRECT": "instagram",
    "INSTAGRAM_PROFILE": "instagram",
    "MESSENGER": "facebook",
    "ON_PAGE": "facebook",
}


def placements_of(targeting: dict[str, Any]) -> list[str] | None:
    """Redes fixadas no conjunto, ou None = automático (Advantage+: a Meta escolhe)."""
    platforms = targeting.get("publisher_platforms")
    return list(platforms) if platforms else None


async def delivery_by_platform(
    db: AsyncSession,
    campaign: MetaCampaign,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[dict[str, Any]]:
    """Investimento e alcance por rede (Facebook, Instagram...) desde o início da campanha."""
    conn = await require_connection(db, ads=True)
    async with client_for(conn, transport) as client:
        res = await client.get(
            f"{campaign.external_id}/insights",
            {
                "breakdowns": "publisher_platform",
                "fields": "spend,impressions,reach,clicks",
                "date_preset": "maximum",
            },
        )
    rows = [
        {
            "platform": str(r.get("publisher_platform") or ""),
            "label": PLATFORM_LABELS.get(str(r.get("publisher_platform")), "Outro"),
            "spend": Decimal(str(r.get("spend") or "0")).quantize(Decimal("0.01")),
            "impressions": int(r.get("impressions") or 0),
            "reach": int(r.get("reach") or 0),
            "clicks": int(r.get("clicks") or 0),
        }
        for r in res.get("data") or []
    ]
    return sorted(rows, key=lambda r: r["spend"], reverse=True)


def _check_platforms(platforms: list[str] | None) -> list[str] | None:
    if platforms is None:
        return None
    platforms = list(dict.fromkeys(platforms))
    if "messenger" in platforms and "facebook" not in platforms:
        raise AppError(422, "invalid_placements", "Messenger só funciona junto com o Facebook.")
    if "threads" in platforms and "instagram" not in platforms:
        raise AppError(422, "invalid_placements", "Threads só funciona junto com o Instagram.")
    return platforms


async def _apply_placements(
    client: MetaClient,
    adset_id: str,
    platforms: list[str] | None,
    fallback: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Grava as redes no conjunto e devolve o targeting enviado.

    Lemos o targeting atual da Meta (e não o espelho local) para não apagar nada que tenha sido
    ajustado no Gerenciador; só as chaves de posicionamento mudam.
    """
    current = await client.get(adset_id, {"fields": "targeting,destination_type"})
    only = _ONLY_ON.get(str(current.get("destination_type") or ""))
    if only and platforms != [only]:
        where = PLATFORM_LABELS[only]
        raise AppError(
            422,
            "single_platform_goal",
            f"Este anúncio leva para um destino que só existe no {where}, então ele só "
            f"pode aparecer no {where}. Para alcançar as duas redes, crie uma campanha "
            "com outro destino (ex.: WhatsApp, site ou turbinar publicação).",
        )
    targeting = {
        k: v
        for k, v in (current.get("targeting") or fallback or {}).items()
        if k not in _PLACEMENT_KEYS
    }
    if platforms:
        targeting["publisher_platforms"] = platforms
    await client.post(adset_id, {"targeting": targeting})
    return targeting


async def set_adset_placements(
    db: AsyncSession,
    adset: MetaAdSet,
    platforms: list[str] | None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaAdSet:
    """Troca onde o conjunto aparece. None = automático; lista = só essas redes."""
    platforms = _check_platforms(platforms)
    conn = await require_connection(db, ads=True)
    async with client_for(conn, transport) as client:
        adset.targeting = await _apply_placements(
            client, adset.external_id, platforms, adset.targeting
        )
    await db.flush()
    return adset


async def copy_adset_for(
    db: AsyncSession,
    adset: MetaAdSet,
    platform: str,
    daily_budget: Decimal | None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    """Duplica o conjunto (com os anúncios) para rodar só numa rede, com verba própria.

    No automático a Meta põe o dinheiro onde o resultado sai mais barato, e com pouca verba vai
    quase tudo para uma rede. Um conjunto separado garante investimento na outra. A cópia herda
    o status do original (se o original está ativo, ela já começa a rodar).
    """
    if daily_budget is not None and daily_budget < MIN_DAILY_BUDGET:
        raise AppError(422, "budget_too_low", f"Orçamento diário mínimo: R$ {MIN_DAILY_BUDGET}.")
    conn = await require_connection(db, ads=True)
    async with client_for(conn, transport) as client:
        res = await client.post(
            f"{adset.external_id}/copies",
            {
                "deep_copy": True,
                "status_option": "INHERITED_FROM_SOURCE",
                "rename_options": {"rename_suffix": f" - {PLATFORM_LABELS[platform]}"},
            },
        )
        new_id = str(res.get("copied_adset_id") or res.get("id") or "")
        if not new_id:
            raise AppError(502, "meta_copy_failed", "A Meta não devolveu o conjunto copiado.")
        targeting = await _apply_placements(client, new_id, [platform], adset.targeting)
        if daily_budget is not None:
            await client.post(new_id, {"daily_budget": to_minor(daily_budget)})
    # Espelho local na hora; os anúncios copiados chegam na próxima sincronização (de hora em hora).
    db.add(
        MetaAdSet(
            external_id=new_id,
            campaign_external_id=adset.campaign_external_id,
            name=f"{adset.name} - {PLATFORM_LABELS[platform]}",
            status=adset.status,
            effective_status=adset.effective_status,
            daily_budget=daily_budget if daily_budget is not None else adset.daily_budget,
            lifetime_budget=adset.lifetime_budget,
            optimization_goal=adset.optimization_goal,
            targeting=targeting,
            start_time=adset.start_time,
            end_time=adset.end_time,
        )
    )
    await db.flush()
    return new_id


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


async def search_interests(
    db: AsyncSession, q: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> list[dict[str, Any]]:
    """Interesses do público detalhado (ex.: "marketing digital", "pequenas empresas")."""
    conn = await require_connection(db, ads=True)
    async with client_for(conn, transport) as client:
        res = await client.get(
            "search", {"type": "adinterest", "q": q, "limit": 15, "locale": "pt_BR"}
        )
    return [
        {
            "id": str(i["id"]),
            "name": i.get("name"),
            "path": " > ".join(i.get("path") or []),
            "size_lower": i.get("audience_size_lower_bound"),
            "size_upper": i.get("audience_size_upper_bound"),
        }
        for i in res.get("data", [])
    ]


# --- Assistente ---------------------------------------------------------------------------


def optimization_for(spec: dict[str, Any]) -> str:
    """Meta de desempenho escolhida (ou a padrão do objetivo)."""
    goal = GOALS[spec["goal"]]
    return spec.get("optimization") or goal["optimizations"][0]


def pixel_event_for(spec: dict[str, Any]) -> str:
    return spec.get("pixel_event") or GOALS[spec["goal"]]["pixel_event"] or "LEAD"


def platforms_for(spec: dict[str, Any]) -> list[str] | None:
    """Posicionamentos manuais, ou None = Advantage+ (a Meta escolhe onde mostrar).

    Alguns objetivos só existem numa rede (ex.: curtida só no Facebook): esses fixam a lista.
    Sem `placement_mode` (chamadas antigas), Facebook + Instagram juntos = Advantage+.
    """
    fixed = GOALS.get(spec.get("goal", ""), {}).get("platforms")
    if fixed:
        return list(fixed)
    chosen = list(spec.get("platforms") or ["facebook", "instagram"])
    mode = spec.get("placement_mode")
    if mode == "auto" or (mode is None and set(chosen) == {"facebook", "instagram"}):
        return None
    return chosen


def shows_on_instagram(spec: dict[str, Any]) -> bool:
    platforms = platforms_for(spec)
    return platforms is None or bool({"instagram", "threads"} & set(platforms))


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
    advantage = spec.get("advantage_audience", True) is not False
    out: dict[str, Any] = {
        "geo_locations": geo,
        # Advantage+ audience: a Meta pode ampliar além do público sugerido para achar resultado.
        "targeting_automation": {"advantage_audience": 1 if advantage else 0},
    }
    age_min, age_max = int(spec.get("age_min") or 18), int(spec.get("age_max") or 65)
    age_min, age_max = max(18, age_min), min(65, age_max)
    if advantage:
        if (age_min, age_max) != (18, 65):
            out["age_range"] = [age_min, age_max]  # sugestão
    else:
        out["age_min"], out["age_max"] = age_min, age_max  # limite exato
    if spec.get("genders"):
        out["genders"] = [int(g) for g in spec["genders"]]
    if spec.get("interests"):
        out["flexible_spec"] = [
            {"interests": [{"id": str(i["id"]), "name": i.get("name")} for i in spec["interests"]]}
        ]
    if spec.get("custom_audiences"):
        out["custom_audiences"] = [{"id": str(a)} for a in spec["custom_audiences"]]
    if spec.get("excluded_audiences"):
        out["excluded_custom_audiences"] = [{"id": str(a)} for a in spec["excluded_audiences"]]
    platforms = platforms_for(spec)
    if platforms is not None:
        out["publisher_platforms"] = platforms
    return out


def call_to_action(
    spec: dict[str, Any], conn: MetaConnection, link: str
) -> tuple[str, dict[str, Any] | None]:
    """(link do anúncio, botão) conforme o objetivo."""
    key = spec["goal"]
    goal = GOALS[key]
    destination = goal["destination_type"]
    page_url = f"https://www.facebook.com/{conn.page_id}"
    ig_url = f"https://www.instagram.com/{conn.ig_username or ''}"
    # Conversa: o texto do botão pode mudar (ex.: "Saiba mais"); o destino continua o app.
    chosen = spec.get("cta") if spec.get("cta") in cta_choices(key) else None
    if destination == "WHATSAPP":
        return WHATSAPP_LINK, {
            "type": chosen or "WHATSAPP_MESSAGE",
            "value": {"app_destination": "WHATSAPP"},
        }
    if destination == "MESSENGER":
        return page_url, {
            "type": chosen or "MESSAGE_PAGE",
            "value": {"app_destination": "MESSENGER"},
        }
    if destination == "INSTAGRAM_DIRECT":
        return ig_url, {
            "type": chosen or "INSTAGRAM_MESSAGE",
            "value": {"app_destination": "INSTAGRAM_DIRECT"},
        }
    if destination == "INSTAGRAM_PROFILE":
        return ig_url, {"type": "VIEW_INSTAGRAM_PROFILE", "value": {"link": ig_url}}
    if destination == "PHONE_CALL":
        return page_url, {"type": "CALL_NOW", "value": {"link": f"tel:{spec['phone']}"}}
    if destination == "ON_PAGE":
        return page_url, {"type": "LIKE_PAGE", "value": {"page": conn.page_id}}
    if key == "leads":
        return link or page_url, {
            "type": "SIGN_UP",
            "value": {"lead_gen_form_id": spec["lead_form_id"]},
        }
    if key == "app_installs":
        store = spec["app_store_url"]
        return store, {"type": "INSTALL_MOBILE_APP", "value": {"link": store}}
    link = link or page_url
    return link, {"type": spec.get("cta") or goal["cta"] or "LEARN_MORE", "value": {"link": link}}


def creative_spec(
    spec: dict[str, Any],
    conn: MetaConnection,
    image_hash: str | None,
    *,
    video_id: str | None = None,
    carousel_hashes: list[str] | None = None,
) -> dict[str, Any]:
    """`object_story_spec` do anúncio (imagem, carrossel ou vídeo + texto + botão)."""
    link, cta = call_to_action(spec, conn, spec.get("link") or "")
    story: dict[str, Any] = {"page_id": conn.page_id}
    if video_id:
        video_data: dict[str, Any] = {
            "video_id": video_id,
            "message": spec.get("primary_text") or "",
        }
        if cta:
            video_data["call_to_action"] = cta
        if image_hash:
            video_data["image_hash"] = image_hash
        elif spec.get("_thumbnail_url"):
            video_data["image_url"] = spec["_thumbnail_url"]
        if spec.get("headline"):
            video_data["title"] = spec["headline"]
        if spec.get("description"):
            video_data["link_description"] = spec["description"]
        story["video_data"] = video_data
    else:
        link_data: dict[str, Any] = {"link": link, "message": spec.get("primary_text") or ""}
        if cta:
            link_data["call_to_action"] = cta
        if carousel_hashes:
            # Carrossel: cada cartão tem a própria imagem; título/descrição do anúncio vão no 1º.
            link_data["child_attachments"] = [
                {
                    "link": link,
                    "image_hash": h,
                    **({"name": spec["headline"]} if spec.get("headline") else {}),
                    **({"call_to_action": cta} if cta else {}),
                }
                for h in carousel_hashes
            ]
            link_data["multi_share_optimized"] = True
        elif image_hash:
            link_data["image_hash"] = image_hash
        if spec.get("headline"):
            link_data["name"] = spec["headline"]
        if spec.get("description"):
            link_data["description"] = spec["description"]
        story["link_data"] = link_data
    if conn.ig_user_id and shows_on_instagram(spec):
        story["instagram_user_id"] = conn.ig_user_id
    return story


# Versão vertical (9:16) para Stories: "Placement Asset Customization" da Meta. Um anúncio só,
# com uma mídia por grupo de posicionamentos (cada regra aponta para a mídia pelo rótulo).
_FEED_RULE = {
    "publisher_platforms": ["facebook", "instagram"],
    "facebook_positions": ["feed", "marketplace", "video_feeds", "search"],
    "instagram_positions": ["stream", "explore", "profile_feed", "ig_search"],
}
_STORY_RULE = {
    "publisher_platforms": ["facebook", "instagram", "messenger"],
    "facebook_positions": ["story"],
    "instagram_positions": ["story"],
    "messenger_positions": ["story"],
}


def placement_creative(
    spec: dict[str, Any],
    conn: MetaConnection,
    image_hash: str | None,
    *,
    video_id: str | None = None,
    vertical_hash: str | None = None,
    vertical_video_id: str | None = None,
    vertical_thumbnail: str | None = None,
) -> dict[str, Any]:
    """Criativo com mídia do feed + versão vertical para Stories (`asset_feed_spec`)."""
    link, cta = call_to_action(spec, conn, spec.get("link") or "")
    story: dict[str, Any] = {"page_id": conn.page_id}
    if conn.ig_user_id and shows_on_instagram(spec):
        story["instagram_user_id"] = conn.ig_user_id
    feed: dict[str, Any] = {"spec": dict(_FEED_RULE)}
    vertical: dict[str, Any] = {"spec": dict(_STORY_RULE)}
    asset: dict[str, Any] = {
        "bodies": [{"text": spec.get("primary_text") or ""}],
        "link_urls": [{"website_url": link}],
        "optimization_type": "PLACEMENT",
    }
    if video_id and vertical_video_id:
        asset["ad_formats"] = ["SINGLE_VIDEO"]
        feed_video: dict[str, Any] = {"video_id": video_id, "adlabels": [{"name": "feed"}]}
        if image_hash:
            feed_video["thumbnail_hash"] = image_hash
        elif spec.get("_thumbnail_url"):
            feed_video["thumbnail_url"] = spec["_thumbnail_url"]
        vertical_video: dict[str, Any] = {
            "video_id": vertical_video_id,
            "adlabels": [{"name": "vertical"}],
        }
        if vertical_thumbnail:
            vertical_video["thumbnail_url"] = vertical_thumbnail
        asset["videos"] = [feed_video, vertical_video]
        label_key = "video_label"
    else:
        asset["ad_formats"] = ["SINGLE_IMAGE"]
        asset["images"] = [
            {"hash": image_hash, "adlabels": [{"name": "feed"}]},
            {"hash": vertical_hash, "adlabels": [{"name": "vertical"}]},
        ]
        label_key = "image_label"
    asset["asset_customization_rules"] = [
        {"customization_spec": feed["spec"], label_key: {"name": "feed"}},
        {"customization_spec": vertical["spec"], label_key: {"name": "vertical"}},
    ]
    if spec.get("headline"):
        asset["titles"] = [{"text": spec["headline"]}]
    if spec.get("description"):
        asset["descriptions"] = [{"text": spec["description"]}]
    if cta:
        asset["call_to_action_types"] = [cta["type"]]
        if (cta.get("value") or {}).get("app_destination"):
            # Anúncio de conversa: o botão leva o app de destino junto.
            asset["call_to_actions"] = [
                {"type": cta["type"], "value": {**cta["value"], "link": link}}
            ]
    return {"object_story_spec": story, "asset_feed_spec": asset}


def creative_params(
    spec: dict[str, Any],
    conn: MetaConnection,
    image_hash: str | None,
    **media: Any,
) -> dict[str, Any]:
    """Turbinar usa a publicação existente; os demais montam o anúncio do zero."""
    if spec["goal"] == "post_engagement":
        params: dict[str, Any] = {"object_story_id": spec["object_story_id"]}
        if conn.ig_user_id and shows_on_instagram(spec):
            params["instagram_user_id"] = conn.ig_user_id
        return params
    vertical_keys = ("vertical_hash", "vertical_video_id", "vertical_thumbnail")
    if media.get("vertical_hash") or media.get("vertical_video_id"):
        return placement_creative(spec, conn, image_hash, **media)
    plain = {k: v for k, v in media.items() if k not in vertical_keys}
    return {"object_story_spec": creative_spec(spec, conn, image_hash, **plain)}


def promoted_object(spec: dict[str, Any], conn: MetaConnection) -> dict[str, Any] | None:
    goal = GOALS[spec["goal"]]
    if "pixel" in goal["needs"]:
        return {
            "pixel_id": spec.get("pixel_id") or conn.pixel_id,
            "custom_event_type": pixel_event_for(spec),
        }
    if "app" in goal["needs"]:
        return {"application_id": spec["app_id"], "object_store_url": spec["app_store_url"]}
    if spec["goal"] in PAGE_GOALS:
        return {"page_id": conn.page_id}
    return None


def validate_spec(spec: dict[str, Any], conn: MetaConnection) -> None:
    if spec["goal"] not in GOALS:
        raise AppError(422, "invalid_goal", "Objetivo inválido.")
    goal = GOALS[spec["goal"]]
    needs = goal["needs"]
    optimization = optimization_for(spec)
    if optimization not in goal["optimizations"]:
        raise AppError(
            422, "invalid_optimization", "Meta de desempenho não serve para este objetivo."
        )
    if not conn.page_id:
        raise AppError(409, "no_page", "Escolha a Página do Facebook em Integrações.")
    if "link" in needs and not spec.get("link"):
        raise AppError(422, "link_required", "Informe o link de destino (seu site).")
    if "form" in needs and not spec.get("lead_form_id"):
        raise AppError(422, "form_required", "Escolha o formulário de cadastro (Lead Ads).")
    if spec["goal"] in IG_GOALS and not conn.ig_user_id:
        raise AppError(
            409, "no_instagram", "Ligue o Instagram à Página e salve a Página em Integrações."
        )
    if "pixel" in needs:
        if not (spec.get("pixel_id") or conn.pixel_id):
            raise AppError(
                409, "no_pixel", "Escolha ou crie o pixel em Marketing > Pixel e conversões."
            )
        if pixel_event_for(spec) not in PIXEL_EVENTS:
            raise AppError(422, "invalid_pixel_event", "Evento de conversão inválido.")
    if "phone" in needs and not PHONE_RE.match(spec.get("phone") or ""):
        raise AppError(
            422, "phone_required", "Informe o telefone com DDI e DDD (ex.: +5534999990000)."
        )
    if "app" in needs and not (
        re.fullmatch(r"\d{5,25}", spec.get("app_id") or "") and spec.get("app_store_url")
    ):
        raise AppError(
            422,
            "app_required",
            "Informe o ID do app na Meta e o link da loja (Play Store/App Store).",
        )
    if spec["goal"] == "post_engagement" and not spec.get("object_story_id"):
        raise AppError(422, "post_required", "Escolha a publicação que quer turbinar.")
    kind = spec.get("_creative_kind")
    if ("video" in needs or optimization in VIDEO_OPTIMIZATIONS) and kind != "video":
        raise AppError(422, "video_required", "Este objetivo precisa de um vídeo no anúncio.")
    if spec["goal"] != "post_engagement" and not spec.get("primary_text"):
        raise AppError(422, "text_required", "Escreva o texto do anúncio.")
    if spec.get("cta") and spec["cta"] not in (*LINK_CTAS, *cta_choices(spec["goal"])):
        raise AppError(422, "invalid_cta", "Botão inválido.")
    platforms = platforms_for(spec)
    if platforms is not None:
        if "messenger" in platforms and "facebook" not in platforms:
            raise AppError(422, "invalid_placements", "Messenger só funciona junto com o Facebook.")
        if "threads" in platforms and "instagram" not in platforms:
            raise AppError(422, "invalid_placements", "Threads só funciona junto com o Instagram.")
    _validate_budget(spec)


def _validate_budget(spec: dict[str, Any]) -> None:
    if spec.get("budget_type") == "lifetime":
        if not spec.get("end_time"):
            raise AppError(422, "end_required", "Orçamento total precisa de data de término.")
        start = parse_time(spec.get("start_time")) or datetime.now(UTC)
        end = parse_time(spec["end_time"])
        if end is None or end <= start:
            raise AppError(422, "invalid_dates", "A data de término precisa ser depois do início.")
        days = max(1, (end - start).days)
        total = Decimal(str(spec.get("lifetime_budget") or 0))
        if total < MIN_DAILY_BUDGET * days:
            raise AppError(
                422,
                "budget_too_low",
                f"Orçamento total mínimo para {days} dia(s): R$ {MIN_DAILY_BUDGET * days}.",
            )
        return
    if Decimal(str(spec.get("daily_budget") or 0)) < MIN_DAILY_BUDGET:
        raise AppError(422, "budget_too_low", f"Orçamento diário mínimo: R$ {MIN_DAILY_BUDGET}.")
    if spec.get("end_time"):
        start = parse_time(spec.get("start_time")) or datetime.now(UTC)
        end = parse_time(spec["end_time"])
        if end is None or end <= max(start, datetime.now(UTC)):
            raise AppError(422, "invalid_dates", "O fim precisa ser no futuro e depois do início.")
        # Regra da Meta: conjunto com orçamento diário precisa de pelo menos 24 h no ar.
        if end - max(start, datetime.now(UTC)) < timedelta(hours=24):
            raise AppError(
                422,
                "schedule_too_short",
                "Com orçamento diário, a campanha precisa ficar no ar pelo menos 24 horas. "
                "Aumente a data de fim ou deixe em branco.",
            )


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


async def _video_id(client: MetaClient, conn: MetaConnection, asset: MediaAsset) -> str:
    """Envia o vídeo à conta de anúncios (a Meta baixa da URL pública) e espera processar."""
    if not asset.meta_video_id:
        res = await client.post(
            f"{conn.ad_account_id}/advideos",
            {"file_url": media_service.public_url(asset), "name": asset.filename},
        )
        if not res.get("id"):
            raise AppError(502, "meta_video", "A Meta não devolveu o ID do vídeo.")
        asset.meta_video_id = str(res["id"])
    for attempt in range(VIDEO_POLL_TRIES):
        info = await client.get(asset.meta_video_id, {"fields": "status"})
        state = (info.get("status") or {}).get("video_status")
        if state == "ready":
            break
        if state == "error":
            asset.meta_video_id = None
            raise AppError(
                422,
                "meta_video_error",
                "A Meta não conseguiu processar o vídeo. Tente outro arquivo.",
            )
        if attempt < VIDEO_POLL_TRIES - 1:
            await asyncio.sleep(VIDEO_POLL_DELAY)
    # Se ainda estiver processando, seguimos: o anúncio fica em análise até o vídeo ficar pronto.
    return asset.meta_video_id


async def _video_thumbnail(client: MetaClient, video_id: str) -> str | None:
    res = await client.get(f"{video_id}/thumbnails", {"fields": "uri,is_preferred"})
    thumbs = res.get("data") or []
    preferred = next((t for t in thumbs if t.get("is_preferred")), thumbs[0] if thumbs else None)
    return preferred.get("uri") if preferred else None


async def upload_creative_media(
    client: MetaClient, conn: MetaConnection, spec: dict[str, Any], media: dict[str, Any]
) -> tuple[str | None, dict[str, Any]]:
    """Sobe imagem/vídeo/carrossel para a conta de anúncios. Devolve (image_hash, extras)."""
    extras: dict[str, Any] = {}
    asset: MediaAsset | None = media.get("asset")
    cover: MediaAsset | None = media.get("cover")
    carousel: list[MediaAsset] = media.get("carousel") or []
    image_hash: str | None = None
    if carousel:
        extras["carousel_hashes"] = [await _image_hash(client, conn, a) for a in carousel]
    elif asset is not None and asset.kind == "video":
        extras["video_id"] = await _video_id(client, conn, asset)
        if cover is not None:
            image_hash = await _image_hash(client, conn, cover)
        else:
            thumb = await _video_thumbnail(client, extras["video_id"])
            if not thumb:
                raise AppError(422, "cover_required", "Escolha uma imagem de capa para o vídeo.")
            spec["_thumbnail_url"] = thumb
    elif asset is not None:
        image_hash = await _image_hash(client, conn, asset)
    vertical: MediaAsset | None = media.get("vertical")
    if vertical is not None and not carousel:
        if vertical.kind == "video":
            extras["vertical_video_id"] = await _video_id(client, conn, vertical)
            extras["vertical_thumbnail"] = await _video_thumbnail(
                client, extras["vertical_video_id"]
            )
        else:
            extras["vertical_hash"] = await _image_hash(client, conn, vertical)
    return image_hash, extras


def _first_image(media: dict[str, Any]) -> MediaAsset | None:
    carousel = media.get("carousel") or []
    if carousel:
        return carousel[0]
    asset = media.get("asset")
    if asset is not None and asset.kind == "video":
        return media.get("cover")
    return asset


# Prévias oficiais: a Meta devolve um <iframe> do facebook.com. Guardamos por alguns minutos
# (mesmo criativo + formato = mesma prévia) para o "Ver prévia" ficar instantâneo ao repetir.
PREVIEW_TTL = 600
_preview_cache: dict[str, tuple[float, dict[str, str]]] = {}
_IFRAME_SRC = re.compile(r"""<iframe[^>]*?\ssrc\s*=\s*["']([^"']+)["']""", re.IGNORECASE)


def preview_url(body: str) -> str | None:
    """Endereço do iframe da Meta (só aceitamos facebook.com; nada de HTML cru na tela)."""
    m = _IFRAME_SRC.search(body or "")
    if not m:
        return None
    url = html.unescape(m.group(1)).strip()
    if url.startswith("//"):
        url = "https:" + url
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("https", "http") or not (
        host == "facebook.com" or host.endswith(".facebook.com")
    ):
        return None
    return urlunsplit(parsed._replace(scheme="https"))


def preview_formats(spec: dict[str, Any], *, video: bool) -> list[tuple[str, str]]:
    platforms = platforms_for(spec) or ["facebook", "instagram"]
    formats = []
    if "facebook" in platforms:
        formats.append(("MOBILE_FEED_STANDARD", "Feed do Facebook"))
    if "instagram" in platforms:
        formats.append(("INSTAGRAM_STANDARD", "Feed do Instagram"))
        formats.append(
            ("INSTAGRAM_REELS", "Reels do Instagram")
            if video
            else ("INSTAGRAM_STORY", "Stories do Instagram")
        )
    if "audience_network" in platforms and not ({"facebook", "instagram"} & set(platforms)):
        formats.append(("MOBILE_INTERSTITIAL", "Audience Network"))
    return formats


async def preview(
    db: AsyncSession,
    spec: dict[str, Any],
    media: dict[str, Any],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> list[dict[str, str]]:
    """Prévia oficial da Meta para os posicionamentos principais, pedidas em paralelo."""
    conn = await require_connection(db, ads=True)
    validate_spec(spec, conn)
    async with client_for(conn, transport) as client:
        image_hash, extras = await upload_creative_media(client, conn, spec, media)
        creative = creative_params(spec, conn, image_hash, **extras)
        formats = preview_formats(spec, video=bool(extras.get("video_id")))
        base = json.dumps([conn.ad_account_id, creative], sort_keys=True, default=str)

        async def one(fmt: str, label: str) -> dict[str, str]:
            key = hashlib.sha256(f"{base}|{fmt}".encode()).hexdigest()
            hit = _preview_cache.get(key)
            if hit and hit[0] > time.monotonic():
                return hit[1]
            try:
                res = await client.get(
                    f"{conn.ad_account_id}/generatepreviews",
                    {"creative": creative, "ad_format": fmt},
                )
            except MetaError as exc:
                return {"format": fmt, "label": label, "error": exc.message}
            body = (res.get("data") or [{}])[0].get("body") or ""
            url = preview_url(body)
            if not url:
                logger.warning("generatepreviews %s sem iframe reconhecível: %.300s", fmt, body)
                msg = (
                    "A Meta ainda está processando o vídeo. Tente de novo em 1 ou 2 minutos."
                    if extras.get("video_id")
                    else "A Meta não devolveu a prévia deste formato. Tente de novo."
                )
                return {"format": fmt, "label": label, "error": msg}
            item = {"format": fmt, "label": label, "url": url}
            if len(_preview_cache) > 200:
                _preview_cache.clear()
            _preview_cache[key] = (time.monotonic() + PREVIEW_TTL, item)
            return item

        out = list(await asyncio.gather(*(one(f, label) for f, label in formats)))
    await db.flush()
    return out


def _adset_params(spec: dict[str, Any], conn: MetaConnection, campaign_id: str) -> dict[str, Any]:
    goal = GOALS[spec["goal"]]
    params: dict[str, Any] = {
        "name": f"{spec['name']} · Público",
        "campaign_id": campaign_id,
        "billing_event": "IMPRESSIONS",
        "optimization_goal": optimization_for(spec),
        "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
        "targeting": targeting(spec),
        "status": "PAUSED",
    }
    if spec.get("budget_type") == "lifetime":
        params["lifetime_budget"] = to_minor(Decimal(str(spec["lifetime_budget"])))
    else:
        params["daily_budget"] = to_minor(Decimal(str(spec["daily_budget"])))
    if spec.get("cost_cap"):
        # Limite de custo: a Meta tenta manter o custo médio por resultado abaixo disso.
        params["bid_strategy"] = "COST_CAP"
        params["bid_amount"] = to_minor(Decimal(str(spec["cost_cap"])))
    if goal["destination_type"]:
        params["destination_type"] = goal["destination_type"]
    promoted = promoted_object(spec, conn)
    if promoted:
        params["promoted_object"] = promoted
    if spec.get("start_time"):
        params["start_time"] = spec["start_time"]
    if spec.get("end_time"):
        params["end_time"] = spec["end_time"]
    return params


def _custom_cta(spec: dict[str, Any]) -> bool:
    """Botão trocado num anúncio de conversa (ex.: "Saiba mais" no WhatsApp)?"""
    choices = cta_choices(spec["goal"])
    return bool(choices) and spec.get("cta") in choices[1:]


async def _create_creative(
    client: MetaClient,
    conn: MetaConnection,
    spec: dict[str, Any],
    image_hash: str | None,
    extras: dict[str, Any],
) -> dict[str, Any]:
    """Cria o criativo. Se a Meta recusar a versão vertical ou o botão trocado, cria o anúncio
    padrão (mesma mídia do feed em todos os posicionamentos, botão do objetivo) e avisa em
    `spec["_warnings"]`, em vez de perder a campanha inteira.
    """
    name = f"{spec['name']} · Criativo"
    vertical = bool(extras.get("vertical_hash") or extras.get("vertical_video_id"))
    try:
        return await client.post(
            f"{conn.ad_account_id}/adcreatives",
            {"name": name, **creative_params(spec, conn, image_hash, **extras)},
        )
    except MetaError as exc:
        if not (vertical or _custom_cta(spec)):
            raise
        logger.warning("criativo recusado, tentando o padrão: %s", exc.meta)
        warnings = spec.setdefault("_warnings", [])
        if vertical:
            warnings.append(
                "A Meta não aceitou a versão vertical neste tipo de campanha: o anúncio usa "
                "a mídia do feed também nos Stories."
            )
        if _custom_cta(spec):
            warnings.append(
                'A Meta não aceitou trocar o botão neste tipo de campanha: ficou "Enviar mensagem".'
            )
            spec = {**spec, "cta": None}
        plain = {k: v for k, v in extras.items() if not k.startswith("vertical_")}
        return await client.post(
            f"{conn.ad_account_id}/adcreatives",
            {"name": name, **creative_params(spec, conn, image_hash, **plain)},
        )


async def create_from_wizard(
    db: AsyncSession,
    spec: dict[str, Any],
    media: dict[str, Any],
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> MetaCampaign:
    conn = await require_connection(db, ads=True)
    validate_spec(spec, conn)
    goal = GOALS[spec["goal"]]
    account = conn.ad_account_id
    created: list[str] = []
    async with client_for(conn, transport) as client:
        # Antes de subir mídia e criar qualquer coisa: a conta pode anunciar?
        await billing.require_ready(client, account or "")
        try:
            image_hash, extras = await upload_creative_media(client, conn, spec, media)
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
            adset_params = _adset_params(spec, conn, campaign["id"])
            adset = await client.post(f"{account}/adsets", adset_params)
            created.append(adset["id"])
            creative = await _create_creative(client, conn, spec, image_hash, extras)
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
    thumb = _first_image(media)
    row = MetaCampaign(
        external_id=campaign["id"],
        ad_account_id=account or "",
        name=spec["name"],
        objective=goal["objective"],
        status="PAUSED",
        effective_status="PAUSED",
        created_time=now,
        created_in_crm=True,
        raw={
            "wizard": {
                k: v for k, v in spec.items() if k != "primary_text" and not k.startswith("_")
            }
        },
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
            daily_budget=(
                Decimal(str(spec["daily_budget"]))
                if spec.get("budget_type") != "lifetime"
                else None
            ),
            optimization_goal=adset_params["optimization_goal"],
            targeting=adset_params["targeting"],
            start_time=parse_time(spec.get("start_time")),
            end_time=parse_time(spec.get("end_time")),
            raw={"lifetime_budget": spec.get("lifetime_budget")}
            if spec.get("lifetime_budget")
            else {},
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
            thumbnail_url=media_service.public_url(thumb) if thumb else spec.get("_thumbnail_url"),
            raw={},
            synced_at=now,
        )
    )
    await db.flush()
    return row
