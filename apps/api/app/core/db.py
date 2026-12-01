"""Banco de dados: engine assíncrona, sessão por request e mixins dos modelos."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from functools import lru_cache

from sqlalchemy import JSON, DateTime, MetaData, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.config import get_settings

# Nomes previsíveis para constraints: o Alembic consegue gerar e reverter migrações
# sem nomes aleatórios diferentes em cada banco.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# JSONB no Postgres, JSON genérico no SQLite (testes).
JSONType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPkMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def utcnow() -> datetime:
    return datetime.now(UTC)


class TimestampMixin:
    # `default` (Python) além do `server_default`: o valor já nasce com microssegundos
    # no objeto, o que mantém a paginação por data estável também no SQLite dos testes.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        server_default=func.now(),
        onupdate=utcnow,
        nullable=False,
    )


class SoftDeleteMixin:
    """Exclusão lógica: registros com `deleted_at` preenchido ficam fora das listagens."""

    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


@lru_cache
def get_engine() -> AsyncEngine:
    settings = get_settings()
    return create_async_engine(settings.database_url, pool_pre_ping=True)


@lru_cache
def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Dependência do FastAPI: uma sessão por request (os testes sobrescrevem esta função)."""
    async with get_sessionmaker()() as session:
        yield session
        # Se a requisição gerou eventos para webhooks de saída, avisa o worker para enviar já
        # (o cron de 1 minuto do worker cobre qualquer falha aqui). Import tardio: evita ciclo.
        if session.info.get("webhooks_pending"):
            from app.modules.webhooks.service import kick_if_needed

            await kick_if_needed(session)
