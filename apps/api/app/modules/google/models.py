"""Conexão com a conta Google da Integradata (uma só: o CRM é single-tenant)."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPkMixin


class GoogleConnection(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "google_connections"

    # Cliente OAuth salvo pela tela (Integrações). Sem ele, vale o do .env (GOOGLE_OAUTH_*).
    client_id: Mapped[str | None] = mapped_column(String(200))
    client_secret_enc: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(String(200))
    # Refresh token criptografado (Fernet, app/core/crypto.py): sem a ENCRYPTION_KEY não serve.
    # Nulo = só o cliente OAuth foi salvo; a conta ainda não foi conectada.
    refresh_token_enc: Mapped[str | None] = mapped_column(Text)
    scopes: Mapped[str] = mapped_column(Text, default="")
    calendar_id: Mapped[str] = mapped_column(String(200), default="primary")
    # not_connected (só o cliente salvo) | connected | error
    status: Mapped[str] = mapped_column(String(20), default="not_connected")
    last_error: Mapped[str | None] = mapped_column(Text)
    connected_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
