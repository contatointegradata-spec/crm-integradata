"""Conexão com a conta Google da Integradata (uma só: o CRM é single-tenant)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPkMixin


class GoogleConnection(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "google_connections"

    email: Mapped[str | None] = mapped_column(String(200))
    # Refresh token criptografado (Fernet, app/core/crypto.py): sem a ENCRYPTION_KEY não serve.
    refresh_token_enc: Mapped[str] = mapped_column(Text)
    scopes: Mapped[str] = mapped_column(Text, default="")
    calendar_id: Mapped[str] = mapped_column(String(200), default="primary")
    status: Mapped[str] = mapped_column(String(20), default="connected")  # connected | error
    last_error: Mapped[str | None] = mapped_column(Text)
    connected_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
