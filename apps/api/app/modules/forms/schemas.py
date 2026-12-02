import uuid
from datetime import datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field

from app.core.validators import Name
from app.modules.capture.schemas import RefOut

FieldKey = Literal["name", "email", "phone", "company", "business_type", "message"]


class FormField(BaseModel):
    key: FieldKey
    label: str = Field(min_length=1, max_length=80)
    required: bool = False
    placeholder: str | None = Field(default=None, max_length=120)
    # Só para "business_type": vira uma lista de opções (select).
    options: list[str] | None = Field(default=None, max_length=30)


class FormFields(BaseModel):
    source_id: uuid.UUID | None = None
    title: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=1000)
    fields: list[FormField] | None = Field(default=None, min_length=1, max_length=6)
    submit_label: str | None = Field(default=None, min_length=1, max_length=60)
    success_message: str | None = Field(default=None, min_length=1, max_length=300)
    redirect_url: AnyHttpUrl | None = None
    accent_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    is_active: bool | None = None


class FormIn(FormFields):
    name: Name = Field(max_length=100)
    slug: str = Field(min_length=2, max_length=50)
    source_id: uuid.UUID


class FormUpdate(FormFields):
    name: Name | None = Field(default=None, max_length=100)


class FormOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    source: RefOut | None
    title: str | None
    description: str | None
    fields: list[FormField]
    submit_label: str
    success_message: str
    redirect_url: str | None
    accent_color: str
    is_active: bool
    submissions: int
    last_submission_at: datetime | None
    created_at: datetime
    # Preenchidos pelo router
    page_url: str = ""
    script_url: str = ""
    embed_html: str = ""


class SubmitOut(BaseModel):
    ok: bool
    message: str
    redirect_url: str | None = None
