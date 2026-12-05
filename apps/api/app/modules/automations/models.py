import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin

# Gatilhos. Os de evento chegam pelo `emit_event`; os "de agenda" pelo job diário.
AUTOMATION_TRIGGERS = (
    "lead.captured",
    "contact.created",
    "opportunity.created",
    "opportunity.stage_changed",
    "task.overdue",
    "contract.expiring",
    "company.tagged",  # tag adicionada a uma empresa (prospecção por nicho)
)
SCHEDULED_TRIGGERS = ("task.overdue", "contract.expiring")
ACTION_TYPES = (
    "create_task",
    "add_tag",
    "move_stage",
    "assign_owner",
    "call_webhook",
    "prospect_whatsapp",  # põe a empresa na fila de um nicho (modules/prospecting)
)
CONDITION_OPS = ("equals", "not_equals", "contains", "not_contains", "is_empty", "not_empty")
RUN_STATUSES = ("pending", "success", "skipped", "error")


class Automation(UUIDPkMixin, TimestampMixin, Base):
    """Regra "quando X acontecer, se Y, faça Z" (sem canvas; fluxos complexos ficam no n8n)."""

    __tablename__ = "automations"

    name: Mapped[str] = mapped_column(String(100))
    trigger: Mapped[str] = mapped_column(String(40), index=True)
    # [{"field": "stage.name", "op": "equals", "value": "Reunião agendada"}] — todas valem (E)
    conditions: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)
    # [{"type": "create_task", "params": {"title": "...", "due_days": 1}}] — em ordem
    actions: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    runs_count: Mapped[int] = mapped_column(Integer, default=0)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str | None] = mapped_column(String(20))


class AutomationRun(UUIDPkMixin, TimestampMixin, Base):
    """Uma execução (pendente até o worker processar). Fica como histórico na tela."""

    __tablename__ = "automation_runs"

    automation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("automations.id", ondelete="CASCADE"), index=True
    )
    event: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    # Execuções disparadas por outra automação: limita cascatas (A move etapa → B → A...).
    depth: Mapped[int] = mapped_column(Integer, default=0)
    # Gatilhos de agenda: no máximo uma execução por regra, registro e dia.
    dedupe_key: Mapped[str | None] = mapped_column(String(200), unique=True)
    detail: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
