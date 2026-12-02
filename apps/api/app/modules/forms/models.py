import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.modules.capture.models import CaptureSource

# Campos que um formulário pode ter. As chaves são as mesmas que a captura entende.
FORM_FIELD_KEYS = ("name", "email", "phone", "company", "business_type", "message")


class Form(UUIDPkMixin, TimestampMixin, Base):
    """Formulário embutível em qualquer site (iframe ou script).

    Cada envio vira uma captura da fonte vinculada: as regras de deduplicação,
    oportunidade, tarefa e webhooks são as da fonte (ver ADR-033).
    """

    __tablename__ = "forms"

    name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(50), unique=True)
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("capture_sources.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    # [{"key": "name", "label": "Seu nome", "required": true, "options": [...]}]
    fields: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)
    submit_label: Mapped[str] = mapped_column(String(60), default="Enviar")
    success_message: Mapped[str] = mapped_column(
        String(300), default="Recebemos seus dados. Em breve entraremos em contato."
    )
    # Se preenchido, o navegador vai para esta URL depois do envio (ex.: página de obrigado).
    redirect_url: Mapped[str | None] = mapped_column(String(500))
    accent_color: Mapped[str] = mapped_column(String(9), default="#111827")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    submissions: Mapped[int] = mapped_column(Integer, default=0)
    last_submission_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    source: Mapped["CaptureSource | None"] = relationship(lazy="selectin")
