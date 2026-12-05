"""Estúdio de conteúdo: a IA escreve uma leva de posts e o CRM desenha as artes (ADR-065).

Fluxo:
1. Perfil de marca por conta de marketing (sobre, público, oferta, pilares, tom, cores).
2. "Gerar" pede ao Claude N posts (arte única ou carrossel) e salva cada um como **rascunho**
   em `social_posts`, com os textos das artes em `studio` e as imagens geradas por `cards.py`.
3. Na revisão dá para editar textos (a arte é redesenhada) e excluir.
4. "Agendar" distribui os rascunhos escolhidos nos horários do perfil (dias e horas), e o worker
   `publish_posts` publica no Facebook e no Instagram como qualquer publicação agendada.
"""

import logging
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import anthropic
from anthropic.types import ToolChoiceToolParam, ToolParam
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_tz, today_local
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.assistant import service as assistant_service
from app.modules.marketing import accounts, cards
from app.modules.marketing import media as media_service
from app.modules.marketing import posts as posts_service
from app.modules.marketing.models import ContentProfile, MediaAsset, MetaConnection, SocialPost

logger = logging.getLogger("app.marketing.studio")

MAX_PER_BATCH = 12
MAX_SLIDES = 8
DEFAULT_TIMES = ["09:00", "18:30"]
DEFAULT_WEEKDAYS = [0, 1, 2, 3, 4, 5]  # segunda a sábado

# Sugestão inicial para a conta da casa (só aparece enquanto o perfil não foi salvo).
HOUSE_DEFAULTS: dict[str, Any] = {
    "about": (
        "Integradata, de Patos de Minas (MG): software, automação, dados e growth para "
        "pequenas e médias empresas. Atendimento no WhatsApp com IA, CRM, tráfego pago e "
        "automações que fazem o negócio vender mais sem contratar mais gente."
    ),
    "audience": (
        "Donos de negócios locais (clínicas, lojas, academias, prestadores de serviço) que "
        "vendem pelo WhatsApp e perdem clientes por demora no atendimento ou por falta de "
        "acompanhamento."
    ),
    "offer": (
        "Implantação de atendimento com IA no WhatsApp + tráfego pago, com diagnóstico "
        "gratuito de 30 minutos."
    ),
    "pillars": [
        "Atendimento com IA no WhatsApp",
        "Tráfego pago para negócio local",
        "Automação e CRM na prática",
        "Erros que fazem perder vendas",
        "Bastidores da Integradata",
    ],
    "tone": "Direto, prático e próximo, sem jargão; frases curtas.",
    "cta": "Chame no WhatsApp e peça o diagnóstico gratuito.",
    "color_bg": "#FFFFFF",
    "color_fg": "#111827",
    "color_accent": "#2563EB",
}

SYSTEM = """Você é o estrategista de conteúdo da marca descrita abaixo e escreve posts para o
feed do Instagram e do Facebook, em português do Brasil.

Regras:
- Cada post entrega valor sozinho: uma ideia clara, útil e específica para o público.
- Título da arte curto (até 12 palavras), forte, sem clickbait vazio. Marque 1 a 3 palavras de
  destaque entre asteriscos, assim: *palavra*.
- Texto de apoio da arte curto (até 45 palavras). Listas: uma linha por item ("1. ...").
- Carrossel: 4 a 7 slides. O 1º é o gancho; os do meio desenvolvem (um ponto por slide); o
  último fecha com a chamada para ação.
- Legenda: 1ª linha é um gancho; depois 2 a 5 parágrafos curtos; termina com a chamada para ação
  do perfil; por fim 3 a 6 hashtags relevantes (em minúsculas, sem acento).
- Nunca invente estatísticas, números de clientes, depoimentos, cases ou resultados. Nada de
  promessa de ganho ("fature R$ X"). Se citar um número, que seja ilustrativo e dito como tal.
- Varie os formatos (lista, erro comum, mito x verdade, passo a passo, pergunta, bastidor) e não
  repita os títulos recentes informados.
"""

POSTS_TOOL: ToolParam = {
    "name": "salvar_posts",
    "description": "Salva a leva de posts gerada.",
    "input_schema": {
        "type": "object",
        "properties": {
            "posts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "pillar": {"type": "string"},
                        "format": {"type": "string", "enum": ["card", "carousel"]},
                        "slides": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "title": {"type": "string"},
                                    "body": {"type": "string"},
                                },
                                "required": ["title", "body"],
                            },
                        },
                        "caption": {"type": "string"},
                    },
                    "required": ["pillar", "format", "slides", "caption"],
                },
            }
        },
        "required": ["posts"],
    },
}


# --- Perfil ---------------------------------------------------------------------------------


async def _connection(db: AsyncSession) -> MetaConnection | None:
    account_id = await accounts.current_account_id(db)
    return await db.scalar(select(MetaConnection).where(MetaConnection.account_id == account_id))


async def get_profile(db: AsyncSession) -> ContentProfile | None:
    account_id = await accounts.current_account_id(db)
    return await db.scalar(select(ContentProfile).where(ContentProfile.account_id == account_id))


async def profile_or_defaults(db: AsyncSession) -> tuple[dict[str, Any], bool]:
    """Perfil salvo, ou uma sugestão (nome e @ da conexão Meta). Devolve (dados, salvo?)."""
    profile = await get_profile(db)
    if profile is not None:
        return {c: getattr(profile, c) for c in PROFILE_FIELDS}, True
    account = await accounts.current_account(db)
    conn = await _connection(db)
    data: dict[str, Any] = {
        "brand_name": account.name,
        "handle": f"@{conn.ig_username}" if conn and conn.ig_username else "",
        "about": "",
        "audience": "",
        "offer": "",
        "pillars": [],
        "tone": "",
        "cta": "",
        "instructions": "",
        "color_bg": "#FFFFFF",
        "color_fg": "#111827",
        "color_accent": "#2563EB",
        "channels": ["facebook", "instagram"],
        "post_times": list(DEFAULT_TIMES),
    }
    if account.is_house:
        data.update(HOUSE_DEFAULTS)
    return data, False


PROFILE_FIELDS = (
    "brand_name",
    "handle",
    "about",
    "audience",
    "offer",
    "pillars",
    "tone",
    "cta",
    "instructions",
    "color_bg",
    "color_fg",
    "color_accent",
    "channels",
    "post_times",
)


async def save_profile(db: AsyncSession, data: dict[str, Any]) -> ContentProfile:
    profile = await get_profile(db)
    if profile is None:
        profile = ContentProfile(account_id=await accounts.current_account_id(db))
        db.add(profile)
    for field in PROFILE_FIELDS:
        if field in data:
            setattr(profile, field, data[field])
    await db.flush()
    return profile


# --- Artes ----------------------------------------------------------------------------------


def _clean_slides(raw: Any) -> list[dict[str, str]]:
    slides = []
    for item in (raw or [])[:MAX_SLIDES]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()[:200]
        body = str(item.get("body") or "").strip()[:600]
        if title or body:
            slides.append({"title": title, "body": body})
    return slides


async def _render(
    db: AsyncSession, profile: dict[str, Any], slides: list[dict[str, str]], user_id: uuid.UUID
) -> list[str]:
    """Desenha os slides e grava cada um como MediaAsset da conta. Devolve os ids."""
    ids = []
    for index, slide in enumerate(slides, start=1):
        jpeg = cards.render_slide(
            title=slide["title"],
            body=slide["body"],
            brand=profile.get("brand_name") or "",
            handle=profile.get("handle") or "",
            bg=profile.get("color_bg") or "#FFFFFF",
            fg=profile.get("color_fg") or "#111827",
            accent=profile.get("color_accent") or "#2563EB",
            index=index,
            total=len(slides),
        )
        asset = await media_service.save_upload(db, jpeg, f"estudio-{index}.jpg", user_id)
        ids.append(str(asset.id))
    return ids


async def _drop_media(db: AsyncSession, ids: list[str]) -> None:
    """Apaga as artes antigas de um post do Estúdio (arquivo e registro)."""
    for raw in ids:
        asset = await db.get(MediaAsset, uuid.UUID(raw))
        if asset is None:
            continue
        media_service.file_path(asset).unlink(missing_ok=True)
        await db.delete(asset)
    await db.flush()


# --- Geração com IA -------------------------------------------------------------------------


async def _recent_titles(db: AsyncSession, limit: int = 40) -> list[str]:
    account_id = await accounts.current_account_id(db)
    rows = (
        await db.execute(
            select(SocialPost.studio)
            .where(SocialPost.account_id == account_id, SocialPost.studio.is_not(None))
            .order_by(SocialPost.created_at.desc())
            .limit(limit)
        )
    ).scalars()
    titles = []
    for studio in rows:
        slides = (studio or {}).get("slides") or []
        if slides:
            titles.append(str(slides[0].get("title", "")).replace("*", ""))
    return titles


def _prompt(
    profile: dict[str, Any],
    count: int,
    fmt: str,
    pillar: str | None,
    theme: str | None,
    recent: list[str],
) -> str:
    formats = {
        "card": "todos em arte única (format=card, 1 slide)",
        "carousel": "todos em carrossel (format=carousel)",
        "mix": "misture: mais ou menos metade arte única e metade carrossel",
    }[fmt]
    pillars = [pillar] if pillar else profile.get("pillars") or []
    lines = [
        f"Marca: {profile.get('brand_name')} ({profile.get('handle') or 'sem @'})",
        f"Sobre: {profile.get('about')}",
        f"Público: {profile.get('audience')}",
        f"Oferta: {profile.get('offer')}",
        f"Tom de voz: {profile.get('tone') or 'claro e direto'}",
        f"Chamada para ação: {profile.get('cta') or 'chame no direct'}",
        "Pilares (distribua os posts entre eles): " + "; ".join(pillars),
    ]
    if profile.get("instructions"):
        lines.append(f"Regras extras da marca: {profile['instructions']}")
    if theme:
        lines.append(f"Tema desta leva: {theme}")
    if recent:
        lines.append("Títulos recentes (não repita): " + " | ".join(recent[:40]))
    lines.append(f"Gere {count} posts, {formats}. Use a ferramenta salvar_posts.")
    return "\n".join(lines)


async def _ask_model(prompt: str) -> list[dict[str, Any]]:
    """Chama o Claude e devolve a lista `posts` da ferramenta. Os testes trocam esta função."""
    client = assistant_service._client()  # mesmo cliente/chave do assistente
    try:
        response = await client.messages.create(
            model=get_settings().assistant_model,
            max_tokens=16000,
            system=SYSTEM,
            tools=[POSTS_TOOL],
            tool_choice=ToolChoiceToolParam(type="tool", name="salvar_posts"),
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.RateLimitError as exc:
        raise AppError(429, "ai_rate_limited", "A IA está ocupada. Tente em instantes.") from exc
    except anthropic.AuthenticationError as exc:
        raise AppError(502, "ai_auth", "ANTHROPIC_API_KEY inválida.") from exc
    except anthropic.APIError as exc:
        logger.warning("estúdio: falha na IA", extra={"error": str(exc)})
        raise AppError(502, "ai_error", "A IA não respondeu. Tente de novo.") from exc
    for block in response.content:
        if block.type == "tool_use":
            posts = block.input.get("posts") if isinstance(block.input, dict) else None
            if isinstance(posts, list):
                return [p for p in posts if isinstance(p, dict)]
    if response.stop_reason == "max_tokens":
        raise AppError(502, "ai_truncated", "A resposta da IA ficou grande demais. Gere menos.")
    raise AppError(502, "ai_empty", "A IA não devolveu posts. Tente de novo.")


async def generate(
    db: AsyncSession,
    *,
    count: int,
    fmt: str,
    pillar: str | None,
    theme: str | None,
    user_id: uuid.UUID,
) -> list[SocialPost]:
    if not assistant_service.configured():
        raise AppError(409, "ai_not_configured", "Configure a ANTHROPIC_API_KEY no servidor.")
    profile, saved = await profile_or_defaults(db)
    if not saved:
        raise AppError(409, "no_profile", "Salve o perfil da marca antes de gerar.")
    if not (profile.get("about") or "").strip() or not (pillar or profile.get("pillars")):
        raise AppError(422, "profile_incomplete", "Preencha 'Sobre' e pelo menos um pilar.")
    count = max(1, min(count, MAX_PER_BATCH))
    prompt = _prompt(profile, count, fmt, pillar, theme, await _recent_titles(db))
    items = await _ask_model(prompt)

    channels = [c for c in (profile.get("channels") or []) if c in posts_service.CHANNELS]
    account_id = await accounts.current_account_id(db)
    created = []
    for item in items[:count]:
        slides = _clean_slides(item.get("slides"))
        if not slides:
            continue
        kind = "carousel" if len(slides) > 1 else "card"
        post = SocialPost(
            account_id=account_id,
            caption=str(item.get("caption") or "")[: posts_service.IG_CAPTION_MAX],
            media_ids=await _render(db, profile, slides, user_id),
            channels=channels or ["facebook", "instagram"],
            status="draft",
            permalinks={},
            errors={},
            metrics={},
            created_by_id=user_id,
            studio={
                "pillar": str(item.get("pillar") or "")[:120],
                "format": kind,
                "slides": slides,
            },
        )
        db.add(post)
        created.append(post)
    await db.flush()
    if not created:
        raise AppError(502, "ai_empty", "A IA não devolveu posts. Tente de novo.")
    return created


async def update_post(
    db: AsyncSession,
    post: SocialPost,
    *,
    caption: str,
    slides: list[dict[str, str]],
    channels: list[str] | None,
    user_id: uuid.UUID,
) -> SocialPost:
    if post.studio is None:
        raise AppError(422, "not_studio", "Esta publicação não foi criada pelo Estúdio.")
    if post.status not in ("draft", "scheduled", "error"):
        raise AppError(409, "already_published", "Publicação já enviada não pode ser editada.")
    clean = _clean_slides(slides)
    if not clean:
        raise AppError(422, "no_slides", "Escreva o texto de pelo menos uma arte.")
    if clean != post.studio.get("slides"):
        profile, _ = await profile_or_defaults(db)
        old = list(post.media_ids or [])
        post.media_ids = await _render(db, profile, clean, user_id)
        await _drop_media(db, old)
    post.caption = caption[: posts_service.IG_CAPTION_MAX]
    if channels:
        post.channels = list(dict.fromkeys(channels))
    post.studio = {
        **post.studio,
        "slides": clean,
        "format": "carousel" if len(clean) > 1 else "card",
    }
    await db.flush()
    return post


async def delete_post(db: AsyncSession, post: SocialPost) -> None:
    if post.status in ("published", "publishing", "partial"):
        raise AppError(409, "already_published", "Publicação já enviada não pode ser excluída.")
    ids = list(post.media_ids or [])
    await db.delete(post)
    await db.flush()
    if post.studio is not None:
        await _drop_media(db, ids)


# --- Agendamento em massa -------------------------------------------------------------------


def _parse_times(raw: list[str]) -> list[time]:
    out = set()
    for value in raw:
        try:
            hh, mm = value.split(":")
            out.add(time(int(hh), int(mm)))
        except ValueError as exc:
            raise AppError(422, "invalid_time", f"Horário inválido: {value}") from exc
    return sorted(out)


def _aware(value: datetime) -> datetime:
    """O SQLite devolve datas sem fuso; no banco elas estão em UTC."""
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def slots(
    start: date,
    times: list[time],
    weekdays: list[int],
    count: int,
    taken: set[datetime],
    now: datetime,
) -> list[datetime]:
    """Próximos `count` horários livres a partir de `start` (fuso do negócio)."""
    tz = business_tz()
    out: list[datetime] = []
    day = start
    limit = start + timedelta(days=400)
    while len(out) < count and day <= limit:
        if day.weekday() in weekdays:
            for t in times:
                moment = datetime.combine(day, t, tzinfo=tz)
                if moment > now + timedelta(minutes=5) and moment not in taken:
                    out.append(moment)
                    if len(out) == count:
                        break
        day += timedelta(days=1)
    return out


async def schedule_many(
    db: AsyncSession,
    posts: list[SocialPost],
    *,
    start: date | None,
    times: list[str],
    weekdays: list[int],
    now: datetime,
) -> list[SocialPost]:
    if not posts:
        raise AppError(422, "no_posts", "Escolha pelo menos uma publicação.")
    for post in posts:
        if post.status not in ("draft", "error"):
            raise AppError(409, "not_draft", "Só rascunhos podem ser agendados aqui.")
        await posts_service.validate(db, post.caption, post.media_ids, post.channels)
    parsed = _parse_times(times or DEFAULT_TIMES)
    days = sorted({d for d in weekdays if 0 <= d <= 6}) or DEFAULT_WEEKDAYS
    account_id = await accounts.current_account_id(db)
    taken = {
        _aware(when).astimezone(business_tz())
        for when in (
            await db.execute(
                select(SocialPost.scheduled_at).where(
                    SocialPost.account_id == account_id,
                    SocialPost.status == "scheduled",
                    SocialPost.scheduled_at.is_not(None),
                )
            )
        ).scalars()
        if when is not None
    }
    free = slots(start or today_local(), parsed, days, len(posts), taken, now)
    if len(free) < len(posts):
        raise AppError(422, "no_slots", "Não há horários livres suficientes.")
    for post, when in zip(posts, free, strict=True):
        # Grava em UTC (como o resto do CRM); a tela mostra no fuso do navegador.
        post.status, post.scheduled_at, post.errors = "scheduled", when.astimezone(UTC), {}
    await db.flush()
    return posts
