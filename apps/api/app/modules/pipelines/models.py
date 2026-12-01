"""Pipelines de vendas e suas etapas (configuráveis em Configurações)."""

import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, TimestampMixin, UUIDPkMixin

# open = negociação em andamento; won/lost = etapas finais (ganha/perdida)
STAGE_KINDS = ("open", "won", "lost")


class Pipeline(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "pipelines"

    name: Mapped[str] = mapped_column(String(100))
    position: Mapped[int] = mapped_column(Integer, default=0)
    # Arquivado some do seletor, mas as oportunidades antigas continuam acessíveis.
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)

    stages: Mapped[list["Stage"]] = relationship(
        lazy="selectin", order_by="Stage.position", cascade="all, delete-orphan"
    )


class Stage(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "pipeline_stages"

    pipeline_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("pipelines.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    # Tom da paleta (neutral, brand, info, success, warning, danger)
    color: Mapped[str] = mapped_column(String(20), default="neutral")
    # Chance de fechar (0-100), usada no forecast ponderado
    probability: Mapped[int] = mapped_column(Integer, default=0)
    kind: Mapped[str] = mapped_column(String(10), default="open")
    position: Mapped[int] = mapped_column(Integer, default=0)
