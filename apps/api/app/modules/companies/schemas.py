import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.crud import UserRef
from app.core.validators import CEP, CNPJ, UF, Email, Instagram, Name, OptStr, PhoneBR, Url
from app.modules.tags.schemas import TagOut

CompanySize = Literal["mei", "me", "epp", "medio", "grande"]
CompanySort = Literal["name", "-name", "created_at", "-created_at", "updated_at", "-updated_at"]


class CompanyFields(BaseModel):
    """Campos editáveis (todos opcionais; usados no PATCH)."""

    legal_name: OptStr = Field(default=None, max_length=200)
    cnpj: CNPJ = None
    email: Email = None
    phone: PhoneBR = None
    website: Url = None
    instagram: Instagram = None
    segment: OptStr = Field(default=None, max_length=100)
    size: CompanySize | None = None
    address: OptStr = Field(default=None, max_length=300)
    city: OptStr = Field(default=None, max_length=100)
    state: UF = None
    zip_code: CEP = None
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    google_place_id: OptStr = Field(default=None, max_length=300)
    rating: float | None = Field(default=None, ge=0, le=5)
    reviews_count: int | None = Field(default=None, ge=0)
    source: OptStr = Field(default=None, max_length=100)
    notes: OptStr = Field(default=None, max_length=10000)
    owner_id: uuid.UUID | None = None
    custom_fields: dict[str, Any] | None = None
    tag_ids: list[uuid.UUID] | None = None


class CompanyIn(CompanyFields):
    name: Name


class CompanyUpdate(CompanyFields):
    name: Name | None = None


class CompanyRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    legal_name: str | None
    cnpj: str | None
    email: str | None
    phone: str | None
    website: str | None
    instagram: str | None
    segment: str | None
    size: str | None
    address: str | None
    city: str | None
    state: str | None
    zip_code: str | None
    latitude: float | None
    longitude: float | None
    google_place_id: str | None
    rating: float | None
    reviews_count: int | None
    source: str | None
    notes: str | None
    owner: UserRef | None
    custom_fields: dict[str, Any]
    tags: list[TagOut]
    created_at: datetime
    updated_at: datetime
    contacts_count: int = 0
