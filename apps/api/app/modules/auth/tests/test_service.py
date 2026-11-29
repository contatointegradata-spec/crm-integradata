import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.auth import service


async def test_create_user_normalizes_email(db: AsyncSession) -> None:
    user = await service.create_user(
        db, email="  Fulano@Integradata.COM ", name=" Fulano ", password="x" * 12
    )
    assert user.email == "fulano@integradata.com"
    assert user.name == "Fulano"
    assert user.role == "member"


async def test_create_user_rejects_weak_password(db: AsyncSession) -> None:
    with pytest.raises(AppError) as exc:
        await service.create_user(db, email="a@b.com", name="A", password="curta")
    assert exc.value.code == "weak_password"


async def test_create_user_rejects_duplicate(db: AsyncSession) -> None:
    await service.create_user(db, email="a@b.com", name="A", password="x" * 12)
    with pytest.raises(AppError) as exc:
        await service.create_user(db, email="A@B.com", name="B", password="y" * 12)
    assert exc.value.code == "email_taken"
