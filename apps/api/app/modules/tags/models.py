"""Tags: etiquetas livres aplicadas a contatos e empresas (ex.: "origem:busca-ia", "vip")."""

from sqlalchemy import Column, ForeignKey, String, Table, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPkMixin


class Tag(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "tags"

    name: Mapped[str] = mapped_column(String(60), unique=True)
    # Nome de um tom da paleta (neutral, brand, success, warning, danger, info),
    # não um hex: assim a tag acompanha o tema.
    color: Mapped[str] = mapped_column(String(20), default="neutral")


# Tabelas de ligação (muitos-para-muitos). Excluir a tag remove os vínculos (CASCADE).
contact_tags = Table(
    "contact_tags",
    Base.metadata,
    Column("contact_id", Uuid, ForeignKey("contacts.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", Uuid, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)

company_tags = Table(
    "company_tags",
    Base.metadata,
    Column("company_id", Uuid, ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", Uuid, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)
