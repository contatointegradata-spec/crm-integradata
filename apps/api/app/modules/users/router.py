"""Lista de usuários para seletores (responsável, atribuído a)."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.auth.schemas import UserOut

router = APIRouter(prefix="/users", tags=["users"])


@router.get("", response_model=list[UserOut], summary="Usuários ativos")
async def list_users(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[UserOut]:
    stmt = (
        select(User).where(User.deleted_at.is_(None), User.is_active.is_(True)).order_by(User.name)
    )
    return [UserOut.model_validate(u) for u in (await db.execute(stmt)).scalars()]
