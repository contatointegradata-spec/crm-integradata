"""Rotas do Estúdio de conteúdo (`/marketing/studio/*`), na conta do header X-Marketing-Account."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError
from app.modules.assistant import service as assistant_service
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.marketing import accounts, studio
from app.modules.marketing.models import SocialPost
from app.modules.marketing.router import _get_post, _post_out, account_scope
from app.modules.marketing.schemas import (
    ContentProfileIn,
    ContentProfileOut,
    PostOut,
    StudioGenerateIn,
    StudioPostUpdate,
    StudioScheduleIn,
)

router = APIRouter(
    prefix="/marketing/studio", tags=["marketing"], dependencies=[Depends(account_scope)]
)


async def _profile_out(db: AsyncSession) -> ContentProfileOut:
    data, saved = await studio.profile_or_defaults(db)
    return ContentProfileOut(**data, saved=saved, ai_configured=assistant_service.configured())


@router.get("/profile", response_model=ContentProfileOut, summary="Perfil de marca")
async def get_profile(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> ContentProfileOut:
    return await _profile_out(db)


@router.put("/profile", response_model=ContentProfileOut, summary="Salvar perfil de marca")
async def save_profile(
    data: ContentProfileIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContentProfileOut:
    profile = await studio.save_profile(db, data.model_dump())
    await record_audit(
        db,
        action="marketing.studio_profile_saved",
        actor=user,
        entity_type="content_profile",
        entity_id=profile.id,
    )
    await db.commit()
    return await _profile_out(db)


@router.get("/posts", response_model=list[PostOut], summary="Posts do Estúdio")
async def list_posts(
    status_: str = Query(default="draft", alias="status"),  # draft, scheduled… ou "all"
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[PostOut]:
    stmt = select(SocialPost).where(
        SocialPost.account_id == await accounts.current_account_id(db),
        SocialPost.studio.is_not(None),
    )
    if status_ != "all":
        stmt = stmt.where(SocialPost.status == status_)
    stmt = stmt.order_by(SocialPost.created_at.desc()).limit(200)
    return [await _post_out(db, p) for p in (await db.execute(stmt)).scalars()]


@router.post(
    "/generate", response_model=list[PostOut], status_code=201, summary="Gerar posts com IA"
)
async def generate(
    data: StudioGenerateIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[PostOut]:
    created = await studio.generate(
        db,
        count=data.count,
        fmt=data.format,
        pillar=(data.pillar or "").strip() or None,
        theme=(data.theme or "").strip() or None,
        user_id=user.id,
    )
    await record_audit(
        db,
        action="marketing.studio_generated",
        actor=user,
        entity_type="content_profile",
        changes={"count": len(created), "format": data.format},
    )
    await db.commit()
    return [await _post_out(db, p) for p in created]


@router.put("/posts/{post_id}", response_model=PostOut, summary="Editar post (redesenha a arte)")
async def update_post(
    post_id: uuid.UUID,
    data: StudioPostUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PostOut:
    post = await studio.update_post(
        db,
        await _get_post(db, post_id),
        caption=data.caption,
        slides=[s.model_dump() for s in data.slides],
        channels=list(data.channels) or None,
        user_id=user.id,
    )
    await db.commit()
    return await _post_out(db, post)


@router.delete(
    "/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir post e artes"
)
async def delete_post(
    post_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> Response:
    await studio.delete_post(db, await _get_post(db, post_id))
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/schedule", response_model=list[PostOut], summary="Agendar vários rascunhos")
async def schedule(
    data: StudioScheduleIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[PostOut]:
    posts = [await _get_post(db, pid) for pid in dict.fromkeys(data.post_ids)]
    if any(p.studio is None for p in posts):
        raise AppError(422, "not_studio", "Escolha só publicações do Estúdio.")
    # Mesma ordem em que aparecem na tela (mais antigos primeiro).
    posts.sort(key=lambda p: p.created_at)
    await studio.schedule_many(
        db,
        posts,
        start=data.start_date,
        times=list(data.times),
        weekdays=list(data.weekdays),
        now=datetime.now(UTC),
    )
    await record_audit(
        db,
        action="marketing.studio_scheduled",
        actor=user,
        entity_type="content_profile",
        changes={"count": len(posts)},
    )
    await db.commit()
    return [await _post_out(db, p) for p in posts]
