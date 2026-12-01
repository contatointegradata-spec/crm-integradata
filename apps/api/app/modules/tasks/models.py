import uuid
from datetime import date, datetime, time
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, ForeignKey, String, Text, Time, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, SoftDeleteMixin, TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.modules.auth.models import User
    from app.modules.companies.models import Company
    from app.modules.contacts.models import Contact

TASK_KINDS = ("todo", "call", "meeting", "follow_up", "email", "whatsapp")
TASK_PRIORITIES = ("low", "normal", "high")
TASK_STATUSES = ("open", "done", "canceled")
RECURRENCES = ("none", "daily", "weekly", "monthly", "yearly")


class Task(UUIDPkMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "tasks"

    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(20), default="todo")
    priority: Mapped[str] = mapped_column(String(10), default="normal")
    status: Mapped[str] = mapped_column(String(10), default="open", index=True)
    # Prazo em data + hora opcional, no fuso do negócio (APP_TIMEZONE). Separar a data
    # evita que uma tarefa "para hoje" mude de dia por causa de conversão de fuso.
    due_date: Mapped[date | None] = mapped_column(Date, index=True)
    due_time: Mapped[time | None] = mapped_column(Time)
    recurrence: Mapped[str] = mapped_column(String(10), default="none")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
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

    assignee: Mapped["User | None"] = relationship(lazy="selectin")
    contact: Mapped["Contact | None"] = relationship(lazy="selectin")
    company: Mapped["Company | None"] = relationship(lazy="selectin")
