import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType, SoftDeleteMixin, TimestampMixin, UUIDPkMixin
from app.modules.tags.models import Tag, contact_tags

if TYPE_CHECKING:
    from app.modules.auth.models import User
    from app.modules.companies.models import Company

# Status de relacionamento
CONTACT_STATUSES = ("lead", "prospect", "customer", "former_customer", "partner")
# LGPD: base legal do tratamento e situação do consentimento
LEGAL_BASES = ("consent", "legitimate_interest", "contract", "other")
CONSENT_STATUSES = ("unknown", "opt_in", "opt_out")


class Contact(UUIDPkMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "contacts"
    __table_args__ = (
        Index(
            "ix_contacts_search_text_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
    )

    name: Mapped[str] = mapped_column(String(200))
    job_title: Mapped[str | None] = mapped_column(String(150))
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="SET NULL"), index=True
    )
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(2))
    source: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), default="lead", index=True)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    legal_basis: Mapped[str | None] = mapped_column(String(30))
    consent_status: Mapped[str] = mapped_column(String(10), default="unknown")
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    custom_fields: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    search_text: Mapped[str] = mapped_column(Text, default="")
    # Última interação registrada na timeline (para "sem contato há X dias").
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    emails: Mapped[list["ContactEmail"]] = relationship(
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="(ContactEmail.is_primary.desc(), ContactEmail.created_at)",
    )
    phones: Mapped[list["ContactPhone"]] = relationship(
        lazy="selectin",
        cascade="all, delete-orphan",
        order_by="(ContactPhone.is_primary.desc(), ContactPhone.created_at)",
    )
    tags: Mapped[list[Tag]] = relationship(
        secondary=contact_tags, lazy="selectin", order_by=Tag.name
    )
    company: Mapped["Company | None"] = relationship(lazy="selectin")
    owner: Mapped["User | None"] = relationship(lazy="selectin")


class ContactEmail(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "contact_emails"

    contact_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(320), index=True)  # minúsculas
    label: Mapped[str | None] = mapped_column(String(30))  # trabalho, pessoal...
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class ContactPhone(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "contact_phones"

    contact_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="CASCADE"), index=True
    )
    phone: Mapped[str] = mapped_column(String(20), index=True)  # E.164
    label: Mapped[str | None] = mapped_column(String(30))
    is_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
