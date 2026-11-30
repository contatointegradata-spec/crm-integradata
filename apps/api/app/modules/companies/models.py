import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import Float, ForeignKey, Index, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, JSONType, SoftDeleteMixin, TimestampMixin, UUIDPkMixin
from app.modules.tags.models import Tag, company_tags

if TYPE_CHECKING:
    from app.modules.auth.models import User

COMPANY_SIZES = ("mei", "me", "epp", "medio", "grande")


class Company(UUIDPkMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "companies"
    __table_args__ = (
        # Busca por similaridade (pg_trgm) só existe no Postgres; no SQLite o índice é ignorado.
        Index(
            "ix_companies_search_text_trgm",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
    )

    # Nome de exibição (geralmente o nome fantasia).
    name: Mapped[str] = mapped_column(String(200))
    legal_name: Mapped[str | None] = mapped_column(String(200))  # razão social
    cnpj: Mapped[str | None] = mapped_column(String(14), index=True)  # só dígitos/letras
    email: Mapped[str | None] = mapped_column(String(320))
    phone: Mapped[str | None] = mapped_column(String(20), index=True)  # E.164
    website: Mapped[str | None] = mapped_column(String(300))
    instagram: Mapped[str | None] = mapped_column(String(100))
    segment: Mapped[str | None] = mapped_column(String(100), index=True)  # segmento/nicho
    size: Mapped[str | None] = mapped_column(String(10))  # porte
    address: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(100))
    state: Mapped[str | None] = mapped_column(String(2))
    zip_code: Mapped[str | None] = mapped_column(String(9))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    google_place_id: Mapped[str | None] = mapped_column(String(300), index=True)
    rating: Mapped[float | None] = mapped_column(Float)
    reviews_count: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    custom_fields: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    # Texto normalizado (sem acentos) para busca; mantido pelo service.
    search_text: Mapped[str] = mapped_column(Text, default="")

    tags: Mapped[list[Tag]] = relationship(
        secondary=company_tags, lazy="selectin", order_by=Tag.name
    )
    owner: Mapped["User | None"] = relationship(lazy="selectin")
