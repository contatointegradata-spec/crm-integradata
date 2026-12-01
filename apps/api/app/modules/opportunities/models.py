"""Oportunidades (negócios) do pipeline e o histórico de etapas."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType, SoftDeleteMixin, TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.modules.auth.models import User
    from app.modules.companies.models import Company
    from app.modules.contacts.models import Contact
    from app.modules.pipelines.models import Pipeline, Stage

# Dinheiro sempre em Numeric (nunca float): R$ 0,10 + 0,20 tem de dar 0,30.
Money = Numeric(14, 2)


class Opportunity(UUIDPkMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        Index(
            "ix_opportunities_search_text_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
    )

    title: Mapped[str] = mapped_column(String(200))
    pipeline_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("pipelines.id", ondelete="RESTRICT"), index=True
    )
    stage_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("pipeline_stages.id", ondelete="RESTRICT"), index=True
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="SET NULL"), index=True
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Valor único (projeto/implantação) e/ou recorrente mensal (MRR). Moeda: BRL.
    value: Mapped[Decimal | None] = mapped_column(Money)
    mrr: Mapped[Decimal | None] = mapped_column(Money)
    expected_close_date: Mapped[date | None] = mapped_column(Date, index=True)
    source: Mapped[str | None] = mapped_column(String(100))
    # Produtos/serviços envolvidos (ex.: ["Site", "Tráfego pago"])
    products: Mapped[list[str]] = mapped_column(JSONType, default=list)
    # open | won | lost — espelha o tipo da etapa atual, para filtrar rápido
    status: Mapped[str] = mapped_column(String(10), default="open", index=True)
    lost_reason: Mapped[str | None] = mapped_column(String(300))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stage_entered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Ordem dentro da coluna do kanban (float: inserir entre dois sem renumerar tudo)
    position: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    custom_fields: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    search_text: Mapped[str] = mapped_column(Text, default="")

    pipeline: Mapped["Pipeline"] = relationship(lazy="selectin")
    stage: Mapped["Stage"] = relationship(lazy="selectin")
    contact: Mapped["Contact | None"] = relationship(lazy="selectin")
    company: Mapped["Company | None"] = relationship(lazy="selectin")
    owner: Mapped["User | None"] = relationship(lazy="selectin")


class OpportunityStageHistory(UUIDPkMixin, Base):
    """Cada troca de etapa. Base para "tempo médio por etapa" nos relatórios."""

    __tablename__ = "opportunity_stage_history"

    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("opportunities.id", ondelete="CASCADE"), index=True
    )
    from_stage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("pipeline_stages.id", ondelete="SET NULL")
    )
    to_stage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("pipeline_stages.id", ondelete="SET NULL")
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    # Quanto tempo ficou na etapa anterior
    seconds_in_previous: Mapped[int | None] = mapped_column(Integer)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
