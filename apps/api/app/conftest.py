"""Fixtures compartilhadas dos testes.

Por padrão os testes usam SQLite em memória (rápido, sem Docker). Para rodar
contra Postgres real (como no CI), defina TEST_DATABASE_URL.
"""

import os

os.environ["APP_ENV"] = "test"
os.environ["REDIS_URL"] = ""
os.environ["COOKIE_SECURE"] = "false"
os.environ["LOGIN_MAX_ATTEMPTS"] = "3"

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.db import get_db
from app.main import create_app
from app.models import Base, User
from app.modules.auth import service

get_settings.cache_clear()

ADMIN_EMAIL = "admin@integradata.local"
ADMIN_PASSWORD = "senha-super-secreta"


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    url = os.environ.get("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")
    kwargs = {"poolclass": StaticPool} if url.startswith("sqlite") else {}
    eng = create_async_engine(url, **kwargs)
    async with eng.begin() as conn:
        if eng.dialect.name == "postgresql":
            # Os índices trigram (busca) dependem da extensão; nas migrações ela vem da 0001.
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest.fixture
def sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
async def db(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with sessionmaker() as session:
        yield session


@pytest.fixture
async def client(sessionmaker: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def _override_db() -> AsyncIterator[AsyncSession]:
        async with sessionmaker() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
async def admin(db: AsyncSession) -> User:
    user = await service.create_user(
        db, email=ADMIN_EMAIL, name="Admin", password=ADMIN_PASSWORD, role="admin"
    )
    await db.commit()
    return user


@pytest.fixture
async def logged_client(client: AsyncClient, admin: User) -> AsyncClient:
    """Cliente já logado; o token CSRF fica em `client.headers`."""
    res = await client.post(
        "/api/v1/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    )
    assert res.status_code == 200, res.text
    client.headers["X-CSRF-Token"] = res.json()["csrf_token"]
    return client
