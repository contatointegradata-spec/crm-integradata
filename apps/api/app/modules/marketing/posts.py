"""Publicações orgânicas na Página do Facebook e no Instagram.

- Facebook: 1 imagem → `POST /{page}/photos`; várias → cada foto sobe "não publicada" e o post
  sai em `POST /{page}/feed` com `attached_media`; só texto → `/feed`. Usa o token da Página.
- Instagram: contêiner (`POST /{ig}/media`) → aguardar `status_code=FINISHED` → publicar
  (`POST /{ig}/media_publish`). Carrossel: um contêiner por imagem (`is_carousel_item`) e um
  contêiner CAROUSEL com os filhos. Só JPEG e URL pública (por isso o CRM serve as imagens).
- O Instagram não agenda pela API: o agendamento é do nosso worker (`publish_due`), que roda a
  cada minuto e publica nos dois canais no horário marcado.
"""

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt
from app.core.errors import AppError
from app.modules.marketing import accounts
from app.modules.marketing import media as media_service
from app.modules.marketing.meta.client import MetaClient
from app.modules.marketing.models import MediaAsset, MetaConnection, SocialPost
from app.modules.marketing.service import client_for, require_connection

logger = logging.getLogger("app.marketing.posts")
CHANNELS = ("facebook", "instagram")
MAX_IMAGES = 10
IG_CAPTION_MAX = 2200


async def _assets(db: AsyncSession, ids: list[str]) -> list[MediaAsset]:
    out: list[MediaAsset] = []
    for raw in ids:
        try:
            asset = await db.get(MediaAsset, uuid.UUID(str(raw)))
        except ValueError:
            asset = None
        if asset is None or asset.account_id not in (
            None,
            await accounts.current_account_id(db),
        ):
            raise AppError(422, "invalid_media", "Imagem não encontrada. Envie de novo.")
        if asset.kind != "image":
            raise AppError(
                422, "invalid_media", "Publicações aceitam só imagens (vídeo é para anúncios)."
            )
        out.append(asset)
    return out


async def validate(
    db: AsyncSession, caption: str, media_ids: list[str], channels: list[str]
) -> None:
    if not channels:
        raise AppError(422, "no_channel", "Escolha Facebook e/ou Instagram.")
    if len(media_ids) > MAX_IMAGES:
        raise AppError(422, "too_many_images", f"Use no máximo {MAX_IMAGES} imagens.")
    assets = await _assets(db, media_ids)
    if "instagram" in channels:
        if not assets:
            raise AppError(422, "ig_needs_image", "O Instagram precisa de pelo menos uma imagem.")
        if len(caption) > IG_CAPTION_MAX:
            raise AppError(422, "caption_too_long", "Legenda do Instagram: até 2.200 caracteres.")
        wrong = [a.filename for a in assets if not media_service.instagram_ratio_ok(a)]
        if wrong:
            raise AppError(
                422,
                "ig_ratio",
                "O Instagram aceita imagens de 4:5 (retrato) a 1,91:1 (paisagem). Ajuste: "
                + ", ".join(wrong),
            )
    if "facebook" in channels and not caption.strip() and not assets:
        raise AppError(422, "empty_post", "Escreva um texto ou escolha uma imagem.")


async def _publish_facebook(
    client: MetaClient, conn: MetaConnection, post: SocialPost, assets: list[MediaAsset]
) -> None:
    if not conn.page_id or not conn.page_token_enc:
        raise AppError(409, "no_page", "Escolha a Página do Facebook em Integrações.")
    token = decrypt(conn.page_token_enc)
    page = conn.page_id
    if len(assets) == 1:
        res = await client.post(
            f"{page}/photos",
            {"url": media_service.public_url(assets[0]), "message": post.caption},
            token=token,
        )
        post.fb_post_id = res.get("post_id") or res.get("id")
    elif assets:
        attached = []
        for a in assets:
            photo = await client.post(
                f"{page}/photos",
                {"url": media_service.public_url(a), "published": False},
                token=token,
            )
            attached.append({"media_fbid": photo["id"]})
        res = await client.post(
            f"{page}/feed", {"message": post.caption, "attached_media": attached}, token=token
        )
        post.fb_post_id = res.get("id")
    else:
        res = await client.post(f"{page}/feed", {"message": post.caption}, token=token)
        post.fb_post_id = res.get("id")
    if post.fb_post_id:
        post.permalinks = {
            **post.permalinks,
            "facebook": f"https://www.facebook.com/{post.fb_post_id}",
        }


async def _wait_container(client: MetaClient, container_id: str, token: str | None) -> None:
    """Imagens costumam ficar prontas na hora; vídeos levam mais (não usados aqui)."""
    for attempt in range(10):
        res = await client.get(container_id, {"fields": "status_code,status"}, token=token)
        status = res.get("status_code")
        if status in ("FINISHED", "PUBLISHED"):
            return
        if status in ("ERROR", "EXPIRED"):
            raise AppError(
                422, "ig_container_error", f"O Instagram recusou a mídia: {res.get('status')}"
            )
        await asyncio.sleep(min(2 * (attempt + 1), 6))
    raise AppError(504, "ig_timeout", "O Instagram demorou para processar a imagem. Tente de novo.")


async def _publish_instagram(
    client: MetaClient, conn: MetaConnection, post: SocialPost, assets: list[MediaAsset]
) -> None:
    if not conn.ig_user_id:
        raise AppError(409, "no_instagram", "A Página escolhida não tem Instagram profissional.")
    ig = conn.ig_user_id
    # O token da Página também vale para o Instagram ligado a ela.
    token = decrypt(conn.page_token_enc) if conn.page_token_enc else None
    if len(assets) == 1:
        container = await client.post(
            f"{ig}/media",
            {"image_url": media_service.public_url(assets[0]), "caption": post.caption},
            token=token,
        )
    else:
        children = []
        for a in assets:
            child = await client.post(
                f"{ig}/media",
                {"image_url": media_service.public_url(a), "is_carousel_item": True},
                token=token,
            )
            children.append(child["id"])
        container = await client.post(
            f"{ig}/media",
            {"media_type": "CAROUSEL", "children": ",".join(children), "caption": post.caption},
            token=token,
        )
    await _wait_container(client, container["id"], token)
    published = await client.post(
        f"{ig}/media_publish", {"creation_id": container["id"]}, token=token
    )
    post.ig_media_id = published.get("id")
    if post.ig_media_id:
        info = await client.get(post.ig_media_id, {"fields": "permalink"}, token=token)
        if info.get("permalink"):
            post.permalinks = {**post.permalinks, "instagram": info["permalink"]}


async def publish(
    db: AsyncSession, post: SocialPost, *, transport: httpx.AsyncBaseTransport | None = None
) -> SocialPost:
    """Publica nos canais que ainda não foram publicados. Status final: published/partial/error."""
    conn = await require_connection(db)
    assets = await _assets(db, post.media_ids or [])
    post.status = "publishing"
    await db.flush()
    errors: dict[str, str] = {}
    async with client_for(conn, transport) as client:
        for channel in post.channels:
            if channel == "facebook" and post.fb_post_id:
                continue
            if channel == "instagram" and post.ig_media_id:
                continue
            try:
                if channel == "facebook":
                    await _publish_facebook(client, conn, post, assets)
                else:
                    await _publish_instagram(client, conn, post, assets)
            except AppError as exc:
                errors[channel] = exc.message
                logger.warning(
                    "falha ao publicar", extra={"channel": channel, "error": exc.message}
                )
    done = [
        c
        for c in post.channels
        if (c == "facebook" and post.fb_post_id) or (c == "instagram" and post.ig_media_id)
    ]
    post.errors = errors
    post.status = "published" if not errors else ("partial" if done else "error")
    if done:
        post.published_at = post.published_at or datetime.now(UTC)
    await db.flush()
    return post


async def publish_due(db: AsyncSession, limit: int = 10) -> dict[str, int]:
    """Worker: publica os agendados cujo horário chegou."""
    now = datetime.now(UTC)
    stmt = (
        select(SocialPost)
        .where(SocialPost.status == "scheduled", SocialPost.scheduled_at <= now)
        .order_by(SocialPost.scheduled_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    counts = {"published": 0, "partial": 0, "error": 0}
    for post in list((await db.execute(stmt)).scalars()):
        try:
            with accounts.use_account(post.account_id):  # publica na conta dona do post
                await publish(db, post)
        except AppError as exc:  # sem conexão, por exemplo
            post.status, post.errors = "error", {"geral": exc.message}
        counts[post.status] = counts.get(post.status, 0) + 1
        await db.commit()
    return counts


async def refresh_metrics(
    db: AsyncSession, post: SocialPost, *, transport: httpx.AsyncBaseTransport | None = None
) -> SocialPost:
    """Busca curtidas, comentários, alcance... Métricas que falharem ficam de fora (sem erro)."""
    conn = await require_connection(db)
    token = decrypt(conn.page_token_enc) if conn.page_token_enc else None
    metrics: dict[str, Any] = dict(post.metrics or {})
    async with client_for(conn, transport) as client:
        if post.ig_media_id:
            try:
                res = await client.get(
                    f"{post.ig_media_id}/insights",
                    {"metric": "reach,likes,comments,saved,shares,views"},
                    token=token,
                )
                metrics["instagram"] = {
                    m["name"]: (m.get("values") or [{}])[0].get("value", 0)
                    for m in res.get("data", [])
                }
            except AppError as exc:
                metrics["instagram_error"] = exc.message
        if post.fb_post_id:
            try:
                res = await client.get(
                    post.fb_post_id,
                    {
                        "fields": "reactions.summary(total_count).limit(0),"
                        "comments.summary(total_count).limit(0),shares"
                    },
                    token=token,
                )
                metrics["facebook"] = {
                    "reactions": ((res.get("reactions") or {}).get("summary") or {}).get(
                        "total_count", 0
                    ),
                    "comments": ((res.get("comments") or {}).get("summary") or {}).get(
                        "total_count", 0
                    ),
                    "shares": (res.get("shares") or {}).get("count", 0),
                }
            except AppError as exc:
                metrics["facebook_error"] = exc.message
    post.metrics = metrics
    post.metrics_at = datetime.now(UTC)
    await db.flush()
    return post


def scheduled_in_future(when: datetime | None) -> bool:
    return when is not None and when > datetime.now(UTC) + timedelta(minutes=1)
