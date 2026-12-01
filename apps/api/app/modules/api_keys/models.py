import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin

if TYPE_CHECKING:
    from app.modules.auth.models import User

# Escopos simples (ADR-020): leitura (GET) e escrita (POST/PUT/PATCH/DELETE).
API_KEY_SCOPES = ("read", "write")


class ApiKey(UUIDPkMixin, TimestampMixin, Base):
    """Chave de acesso à API para o n8n, scripts e o MCP.

    A chave completa (`crm_<prefixo>_<segredo>`) só é mostrada na criação. No banco fica
    o prefixo (para reconhecer a chave na tela) e o SHA-256 da chave inteira.
    """

    __tablename__ = "api_keys"

    name: Mapped[str] = mapped_column(String(100))
    prefix: Mapped[str] = mapped_column(String(16), unique=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    scopes: Mapped[list[str]] = mapped_column(JSONType, default=list)
    # As requisições feitas com a chave agem em nome de quem a criou (auditoria, responsável).
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    created_by: Mapped["User | None"] = relationship(lazy="selectin")
