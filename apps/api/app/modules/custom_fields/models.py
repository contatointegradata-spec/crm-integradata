"""Campos personalizados: a definição fica aqui; os valores ficam na coluna JSON
`custom_fields` de cada registro (ex.: contact.custom_fields = {"faturamento": 12000})."""

from typing import Any

from sqlalchemy import Boolean, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin

ENTITIES = ("contact", "company", "opportunity", "contract")
FIELD_TYPES = ("text", "number", "date", "select", "multiselect", "boolean", "url", "currency")


class CustomFieldDefinition(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "custom_field_definitions"
    __table_args__ = (
        UniqueConstraint("entity", "key", name="uq_custom_field_definitions_entity_key"),
    )

    entity: Mapped[str] = mapped_column(String(20), index=True)
    # Chave estável usada no JSON (slug): renomear o rótulo não perde os valores.
    key: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(100))
    field_type: Mapped[str] = mapped_column(String(20))
    # Opções de select/multiselect
    options: Mapped[list[Any] | None] = mapped_column(JSONType)
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
