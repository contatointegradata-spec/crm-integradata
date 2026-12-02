"""Cadências de follow-up e remarketing (o CRM decide QUANDO; o n8n escreve e envia)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin

# lead.qualified: lead qualificado no WhatsApp · stage_entered: oportunidade entrou na etapa X
# remarketing_lost: perdida há N dias · remarketing_silent: sem conversa há N dias
CADENCE_TRIGGERS = ("lead.qualified", "stage_entered", "remarketing_lost", "remarketing_silent")
RUN_STATUSES = ("active", "waiting", "done", "stopped")


class Cadence(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "followup_cadences"

    name: Mapped[str] = mapped_column(String(100))
    trigger: Mapped[str] = mapped_column(String(30), index=True)
    trigger_stage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("pipeline_stages.id", ondelete="SET NULL")
    )
    remarketing_days: Mapped[int | None] = mapped_column(Integer)
    # [{"delay_hours": 2, "objective": "Retomar o interesse e oferecer uma reunião"}]
    steps: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)
    business_hours: Mapped[bool] = mapped_column(Boolean, default=True)
    start_hour: Mapped[int] = mapped_column(Integer, default=8)
    end_hour: Mapped[int] = mapped_column(Integer, default=18)
    weekdays: Mapped[list[int]] = mapped_column(JSONType, default=lambda: [0, 1, 2, 3, 4])
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class FollowupRun(UUIDPkMixin, TimestampMixin, Base):
    """Um contato percorrendo uma cadência."""

    __tablename__ = "followup_runs"

    cadence_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("followup_cadences.id", ondelete="CASCADE"), index=True
    )
    contact_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="CASCADE"), index=True
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("opportunities.id", ondelete="SET NULL")
    )
    step_index: Mapped[int] = mapped_column(Integer, default=0)  # próximo passo a enviar
    next_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    # active: aguardando a hora · waiting: avisamos o n8n e esperamos a confirmação
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    stop_reason: Mapped[str | None] = mapped_column(String(100))
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class FollowupMessage(UUIDPkMixin, TimestampMixin, Base):
    """Cada envio (ou falha) de um passo."""

    __tablename__ = "followup_messages"

    run_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("followup_runs.id", ondelete="CASCADE"), index=True
    )
    step_index: Mapped[int] = mapped_column(Integer)
    objective: Mapped[str | None] = mapped_column(Text)
    text: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))  # sent | failed
    error: Mapped[str | None] = mapped_column(Text)
