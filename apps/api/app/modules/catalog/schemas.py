import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.core.validators import Name


class ServiceIn(BaseModel):
    name: Name = Field(max_length=100)
    category: str | None = Field(default=None, max_length=60)
    description: str | None = Field(default=None, max_length=5000)
    price_from: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    price_note: str | None = Field(default=None, max_length=200)
    duration: str | None = Field(default=None, max_length=60)
    position: int = 0
    is_active: bool = True


class ServiceUpdate(BaseModel):
    name: Name | None = Field(default=None, max_length=100)
    category: str | None = Field(default=None, max_length=60)
    description: str | None = Field(default=None, max_length=5000)
    price_from: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    price_note: str | None = Field(default=None, max_length=200)
    duration: str | None = Field(default=None, max_length=60)
    position: int | None = None
    is_active: bool | None = None


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    category: str | None
    description: str | None
    price_from: Decimal | None
    price_note: str | None
    duration: str | None
    position: int
    is_active: bool


class BulkIn(BaseModel):
    """Importação em lote (migração da planilha): atualiza pelo nome, cria o que faltar."""

    items: list[ServiceIn] = Field(min_length=1, max_length=500)


class BulkOut(BaseModel):
    created: int
    updated: int
