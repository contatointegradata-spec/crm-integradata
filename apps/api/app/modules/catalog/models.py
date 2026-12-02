"""Catálogo de serviços da Integradata (substitui a aba "Serviços" da planilha).

O agente do WhatsApp consulta este catálogo (`GET /services`) para responder sobre o que a
Integradata faz, e as oportunidades usam os nomes em `products`.
"""

from decimal import Decimal

from sqlalchemy import Boolean, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPkMixin


class Service(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "catalog_services"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    category: Mapped[str | None] = mapped_column(String(60))
    description: Mapped[str | None] = mapped_column(Text)
    price_from: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    # Texto livre para o agente: "a partir de R$ 1.500 + R$ 200/mês", "sob consulta"...
    price_note: Mapped[str | None] = mapped_column(String(200))
    duration: Mapped[str | None] = mapped_column(String(60))  # "2 a 4 semanas"
    position: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
