"""Busca de leads por IA: pedidos, resultados e cache do Google Places."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin

RESULT_STATUSES = ("new", "imported", "discarded")


class LeadSearch(UUIDPkMixin, TimestampMixin, Base):
    """Um pedido em linguagem natural e o que a IA entendeu dele."""

    __tablename__ = "lead_searches"

    prompt: Mapped[str] = mapped_column(Text)
    # De onde vieram as empresas: "places" (Google Maps, pago) ou "cnpj" (Receita, gratuita).
    source: Mapped[str] = mapped_column(String(10), default="places", server_default="places")
    # O que a IA extraiu (nicho, cidade, filtros...) — ver schemas.Criteria
    criteria: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="done")  # done | error
    error: Mapped[str | None] = mapped_column(Text)
    found: Mapped[int] = mapped_column(Integer, default=0)  # antes dos filtros
    results_count: Mapped[int] = mapped_column(Integer, default=0)  # depois dos filtros
    places_calls: Mapped[int] = mapped_column(Integer, default=0)
    ai_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 4), default=Decimal(0))
    qualified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )


class LeadResult(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "lead_results"

    search_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lead_searches.id", ondelete="CASCADE"), index=True
    )
    place_id: Mapped[str] = mapped_column(String(200), index=True)
    name: Mapped[str] = mapped_column(String(300))
    address: Mapped[str | None] = mapped_column(String(500))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(2))
    phone: Mapped[str | None] = mapped_column(String(20))  # E.164
    is_mobile: Mapped[bool] = mapped_column(Boolean, default=False)  # provável WhatsApp
    website: Mapped[str | None] = mapped_column(String(500))
    has_own_site: Mapped[bool] = mapped_column(Boolean, default=False)
    instagram: Mapped[str | None] = mapped_column(String(300))
    rating: Mapped[float | None] = mapped_column(Float)
    reviews: Mapped[int | None] = mapped_column(Integer)
    maps_url: Mapped[str | None] = mapped_column(String(500))
    types: Mapped[list[str]] = mapped_column(JSONType, default=list)
    score: Mapped[int | None] = mapped_column(Integer)
    reason: Mapped[str | None] = mapped_column(Text)
    first_message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="new", index=True)
    # Já existe no CRM? (achado pelo telefone)
    existing_contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL")
    )
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL")
    )

    # --- Só nas buscas pela base de CNPJ (ADR-063); place_id fica "cnpj:<14 dígitos>" ---
    cnpj: Mapped[str | None] = mapped_column(String(14), index=True)
    legal_name: Mapped[str | None] = mapped_column(String(300))  # razão social
    email: Mapped[str | None] = mapped_column(String(320))
    phone2: Mapped[str | None] = mapped_column(String(20))
    cnae: Mapped[str | None] = mapped_column(String(7))
    cnae_label: Mapped[str | None] = mapped_column(String(300))
    size: Mapped[str | None] = mapped_column(String(10))  # mei | me | epp | demais
    opened_on: Mapped[date | None] = mapped_column(Date)  # início da atividade
    # Ordem pelos sinais de contato (celular, e-mail direto, empresa nova...); maior = melhor.
    rank: Mapped[int | None] = mapped_column(Integer)
    # Alertas/sinais em códigos (ver cnpj.SIGNALS), ex.: ["celular", "email_contador"].
    signals: Mapped[list[str] | None] = mapped_column(JSONType, default=list)
    # Já existe em Empresas (pelo CNPJ)? / empresa criada (ou vinculada) na importação.
    existing_company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="SET NULL")
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="SET NULL")
    )


class LeadPlaceCache(UUIDPkMixin, TimestampMixin, Base):
    """Cache de 30 dias por consulta (texto) para não pagar duas vezes pela mesma busca."""

    __tablename__ = "lead_place_cache"

    query_key: Mapped[str] = mapped_column(String(300), unique=True)
    places: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
