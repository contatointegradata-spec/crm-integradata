import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.crud import UserRef
from app.core.validators import UF, Email, Name, OptStr, PhoneBR
from app.modules.companies.schemas import CompanyRef
from app.modules.tags.schemas import TagOut

ContactStatus = Literal["lead", "prospect", "customer", "former_customer", "partner"]
LegalBasis = Literal["consent", "legitimate_interest", "contract", "other"]
ConsentStatus = Literal["unknown", "opt_in", "opt_out"]
ContactSort = Literal[
    "name",
    "-name",
    "created_at",
    "-created_at",
    "updated_at",
    "-updated_at",
    "last_activity_at",
    "-last_activity_at",
]

STATUS_LABELS = {
    "lead": "Lead",
    "prospect": "Prospect",
    "customer": "Cliente",
    "former_customer": "Ex-cliente",
    "partner": "Parceiro",
}


class EmailIn(BaseModel):
    email: Email
    label: OptStr = Field(default=None, max_length=30)
    is_primary: bool = False


class PhoneIn(BaseModel):
    phone: PhoneBR
    label: OptStr = Field(default=None, max_length=30)
    is_whatsapp: bool = False
    is_primary: bool = False


class ContactFields(BaseModel):
    job_title: OptStr = Field(default=None, max_length=150)
    company_id: uuid.UUID | None = None
    # Atalho: vincula a uma empresa pelo nome (cria se não existir). Ignorado se vier company_id.
    company_name: OptStr = Field(default=None, max_length=200)
    city: OptStr = Field(default=None, max_length=100)
    state: UF = None
    source: OptStr = Field(default=None, max_length=100)
    owner_id: uuid.UUID | None = None
    legal_basis: LegalBasis | None = None
    consent_status: ConsentStatus | None = None
    consent_at: datetime | None = None
    notes: OptStr = Field(default=None, max_length=10000)
    emails: list[EmailIn] | None = Field(default=None, max_length=10)
    phones: list[PhoneIn] | None = Field(default=None, max_length=10)
    custom_fields: dict[str, Any] | None = None
    tag_ids: list[uuid.UUID] | None = None


class ContactIn(ContactFields):
    name: Name
    status: ContactStatus = "lead"


class ContactUpdate(ContactFields):
    name: Name | None = None
    status: ContactStatus | None = None


class ContactEmailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    email: str
    label: str | None
    is_primary: bool


class ContactPhoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    phone: str
    label: str | None
    is_whatsapp: bool
    is_primary: bool


class ContactRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    job_title: str | None
    company: CompanyRef | None
    city: str | None
    state: str | None
    source: str | None
    status: str
    owner: UserRef | None
    legal_basis: str | None
    consent_status: str
    consent_at: datetime | None
    notes: str | None
    emails: list[ContactEmailOut]
    phones: list[ContactPhoneOut]
    custom_fields: dict[str, Any]
    tags: list[TagOut]
    last_activity_at: datetime | None
    created_at: datetime
    updated_at: datetime
