import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Entity = Literal["contact", "company", "opportunity", "contract"]
FieldType = Literal["text", "number", "date", "select", "multiselect", "boolean", "url", "currency"]


class CustomFieldIn(BaseModel):
    entity: Entity
    label: str = Field(min_length=1, max_length=100)
    # Opcional: se não vier, é gerada a partir do rótulo ("Faturamento anual" -> faturamento_anual)
    key: str | None = Field(default=None, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    field_type: FieldType
    options: list[str] | None = None
    required: bool = False
    position: int = 0


class CustomFieldUpdate(BaseModel):
    # entity, key e tipo não mudam depois de criados (os valores já gravados dependem deles).
    label: str | None = Field(default=None, min_length=1, max_length=100)
    options: list[str] | None = None
    required: bool | None = None
    position: int | None = None


class CustomFieldOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    entity: str
    key: str
    label: str
    field_type: str
    options: list[Any] | None
    required: bool
    position: int
