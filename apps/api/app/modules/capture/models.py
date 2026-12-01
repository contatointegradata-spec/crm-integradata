import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.modules.auth.models import User

CAPTURE_STATUSES = ("created", "updated", "error")


class CaptureSource(UUIDPkMixin, TimestampMixin, Base):
    """Uma origem de leads (site, prospecção do n8n, Meta...) com token e regras próprias.

    O webhook público é `POST /api/v1/capture/webhook/{slug}` com o header
    `X-Capture-Token`. Guardamos só o SHA-256 do token (mostrado uma vez na criação).
    """

    __tablename__ = "capture_sources"

    name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(50), unique=True)
    token_hash: Mapped[str] = mapped_column(String(64))
    token_hint: Mapped[str] = mapped_column(String(8))  # últimos 4 caracteres, para reconhecer
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # --- Regras aplicadas a cada lead que chega ---
    contact_status: Mapped[str] = mapped_column(String(20), default="lead")
    tag_names: Mapped[list[str]] = mapped_column(JSONType, default=list)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    create_opportunity: Mapped[bool] = mapped_column(Boolean, default=True)
    # Sem pipeline/etapa: o primeiro pipeline e a primeira etapa aberta.
    pipeline_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("pipelines.id", ondelete="SET NULL")
    )
    stage_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("pipeline_stages.id", ondelete="SET NULL")
    )
    create_task: Mapped[bool] = mapped_column(Boolean, default=True)
    task_due_days: Mapped[int] = mapped_column(Integer, default=0)  # 0 = hoje

    last_captured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped["User | None"] = relationship(lazy="selectin")


class CaptureEvent(UUIDPkMixin, TimestampMixin, Base):
    """Log de cada envio recebido, com o payload bruto (permite reprocessar)."""

    __tablename__ = "capture_events"
    __table_args__ = (
        # Idempotência: a mesma chave na mesma fonte não gera um segundo lead.
        # (NULL não conflita com NULL, então envios sem chave nunca colidem.)
        UniqueConstraint("source_slug", "idempotency_key", name="uq_capture_events_idempotency"),
    )

    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("capture_sources.id", ondelete="SET NULL"), index=True
    )
    source_slug: Mapped[str] = mapped_column(String(50))
    idempotency_key: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType)
    tracking: Mapped[dict[str, Any] | None] = mapped_column(JSONType)  # UTM, página, referrer
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("opportunities.id", ondelete="SET NULL")
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("tasks.id", ondelete="SET NULL")
    )
    error: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[str | None] = mapped_column(String(64))
