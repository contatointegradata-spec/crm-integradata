"""Contratos: templates, cláusulas, contratos, versões do texto, parcelas e alertas."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType, SoftDeleteMixin, TimestampMixin, UUIDPkMixin
from app.modules.opportunities.models import Money

if TYPE_CHECKING:
    from app.modules.auth.models import User
    from app.modules.companies.models import Company
    from app.modules.contacts.models import Contact
    from app.modules.opportunities.models import Opportunity

CONTRACT_TYPES = ("fixed_project", "recurring", "consulting", "maintenance")
CONTRACT_STATUSES = ("draft", "sent", "signed", "active", "renewing", "ended", "canceled")
PAYMENT_METHODS = ("pix", "boleto", "transfer", "card", "other")
READJUSTMENT_INDEXES = ("none", "ipca", "igpm", "inpc", "fixed")
INSTALLMENT_STATUSES = ("pending", "paid", "canceled")


class ContractTemplate(UUIDPkMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "contract_templates"

    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(String(300))
    contract_type: Mapped[str | None] = mapped_column(String(20))
    # HTML do editor (TipTap) com variáveis {{cliente.nome}}, {{valor}}...
    body_html: Mapped[str] = mapped_column(Text, default="")


class ContractClause(UUIDPkMixin, TimestampMixin, SoftDeleteMixin, Base):
    """Cláusula reutilizável, inserida nos templates pelo editor."""

    __tablename__ = "contract_clauses"

    title: Mapped[str] = mapped_column(String(150))
    body_html: Mapped[str] = mapped_column(Text, default="")


class ContractCounter(Base):
    """Último número usado por ano (INT-2026-0001, INT-2026-0002...)."""

    __tablename__ = "contract_counters"

    year: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    last_number: Mapped[int] = mapped_column(Integer, default=0)


class Contract(UUIDPkMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "contracts"
    __table_args__ = (
        Index(
            "ix_contracts_search_text_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
    )

    number: Mapped[str] = mapped_column(String(20), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    contract_type: Mapped[str] = mapped_column(String(20), default="fixed_project")
    status: Mapped[str] = mapped_column(String(10), default="draft", index=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="SET NULL"), index=True
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("opportunities.id", ondelete="SET NULL"), index=True
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contract_templates.id", ondelete="SET NULL")
    )
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    # Valor total (projeto) e/ou mensal (recorrência). O MRR soma o mensal dos ativos.
    value: Mapped[Decimal | None] = mapped_column(Money)
    monthly_value: Mapped[Decimal | None] = mapped_column(Money)
    payment_method: Mapped[str | None] = mapped_column(String(10))
    payment_terms: Mapped[str | None] = mapped_column(String(300))
    installments_count: Mapped[int | None] = mapped_column(Integer)
    first_due_date: Mapped[date | None] = mapped_column(Date)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date, index=True)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=False)
    renewal_months: Mapped[int] = mapped_column(Integer, default=12)
    readjustment_index: Mapped[str] = mapped_column(String(10), default="none")
    readjustment_rate: Mapped[Decimal | None] = mapped_column(Money)  # % quando "fixed"
    next_readjustment_date: Mapped[date | None] = mapped_column(Date, index=True)
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_reason: Mapped[str | None] = mapped_column(String(300))
    # Texto final do contrato (variáveis já substituídas); editável enquanto rascunho.
    body_html: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    notes: Mapped[str | None] = mapped_column(Text)
    custom_fields: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    search_text: Mapped[str] = mapped_column(Text, default="")

    contact: Mapped["Contact | None"] = relationship(lazy="selectin")
    company: Mapped["Company | None"] = relationship(lazy="selectin")
    opportunity: Mapped["Opportunity | None"] = relationship(lazy="selectin")
    owner: Mapped["User | None"] = relationship(lazy="selectin")
    installments: Mapped[list["Installment"]] = relationship(
        lazy="selectin", order_by="Installment.number", cascade="all, delete-orphan"
    )


class ContractVersion(UUIDPkMixin, Base):
    """Foto do texto a cada alteração (histórico de versões)."""

    __tablename__ = "contract_versions"

    contract_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("contracts.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    body_html: Mapped[str] = mapped_column(Text)
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Installment(UUIDPkMixin, TimestampMixin, Base):
    """Parcela/cobrança simples (sem emissão fiscal nem gateway)."""

    __tablename__ = "contract_installments"

    contract_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("contracts.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    due_date: Mapped[date] = mapped_column(Date, index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    paid_at: Mapped[date | None] = mapped_column(Date)
    paid_amount: Mapped[Decimal | None] = mapped_column(Money)
    notes: Mapped[str | None] = mapped_column(String(300))


class ContractAlert(UUIDPkMixin, Base):
    """Marca que um alerta (ex.: "vence em 30 dias") já virou tarefa — evita repetir."""

    __tablename__ = "contract_alerts"
    __table_args__ = (
        UniqueConstraint(
            "contract_id", "kind", "ref_date", "days_before", name="uq_contract_alerts_key"
        ),
    )

    contract_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("contracts.id", ondelete="CASCADE"), index=True
    )
    # expiration | readjustment
    kind: Mapped[str] = mapped_column(String(20))
    ref_date: Mapped[date] = mapped_column(Date)
    days_before: Mapped[int] = mapped_column(Integer)
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tasks.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
