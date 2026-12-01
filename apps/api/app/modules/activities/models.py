"""Timeline: notas, ligações, reuniões, e-mails e eventos automáticos do sistema."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType, SoftDeleteMixin, TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.modules.auth.models import User

# "system" e "task" são gerados pelo CRM; os demais são registrados à mão.
ACTIVITY_KINDS = ("note", "call", "meeting", "email", "whatsapp", "task", "system")
MANUAL_KINDS = ("note", "call", "meeting", "email", "whatsapp")


class Activity(UUIDPkMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "activities"

    kind: Mapped[str] = mapped_column(String(20), index=True)
    subject: Mapped[str | None] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="CASCADE"), index=True
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("opportunities.id", ondelete="CASCADE"), index=True
    )
    contract_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contracts.id", ondelete="CASCADE"), index=True
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tasks.id", ondelete="SET NULL"), index=True
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    # Dados extras do evento (ex.: {"from": "lead", "to": "customer"}).
    meta: Mapped[dict[str, Any] | None] = mapped_column(JSONType)

    author: Mapped["User | None"] = relationship(lazy="selectin")
