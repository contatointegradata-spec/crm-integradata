"""Definições de campos personalizados e validação dos valores."""

import re
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.text import fold, normalize_url
from app.modules.custom_fields.models import CustomFieldDefinition
from app.modules.custom_fields.schemas import CustomFieldIn, CustomFieldUpdate


def slugify_key(label: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", fold(label)).strip("_")
    if not slug or not slug[0].isalpha():
        slug = f"campo_{slug}"
    return slug[:60]


async def list_definitions(
    db: AsyncSession, entity: str | None = None
) -> list[CustomFieldDefinition]:
    stmt = select(CustomFieldDefinition).order_by(
        CustomFieldDefinition.entity, CustomFieldDefinition.position, CustomFieldDefinition.label
    )
    if entity:
        stmt = stmt.where(CustomFieldDefinition.entity == entity)
    return list((await db.execute(stmt)).scalars())


def _clean_options(options: list[str] | None) -> list[str] | None:
    if options is None:
        return None
    seen: list[str] = []
    for opt in options:
        opt = opt.strip()
        if opt and opt not in seen:
            seen.append(opt)
    return seen


async def create_definition(db: AsyncSession, data: CustomFieldIn) -> CustomFieldDefinition:
    key = data.key or slugify_key(data.label)
    exists = await db.scalar(
        select(CustomFieldDefinition.id).where(
            CustomFieldDefinition.entity == data.entity, CustomFieldDefinition.key == key
        )
    )
    if exists:
        raise AppError(409, "key_taken", f"Já existe um campo com a chave “{key}”.")
    options = _clean_options(data.options)
    if data.field_type in ("select", "multiselect") and not options:
        raise AppError(422, "options_required", "Informe as opções da lista.")
    field = CustomFieldDefinition(
        entity=data.entity,
        key=key,
        label=data.label.strip(),
        field_type=data.field_type,
        options=options if data.field_type in ("select", "multiselect") else None,
        required=data.required,
        position=data.position,
    )
    db.add(field)
    await db.flush()
    return field


async def get_definition(db: AsyncSession, field_id: uuid.UUID) -> CustomFieldDefinition:
    field = await db.get(CustomFieldDefinition, field_id)
    if not field:
        raise AppError(404, "not_found", "Campo personalizado não encontrado.")
    return field


async def update_definition(
    db: AsyncSession, field: CustomFieldDefinition, data: CustomFieldUpdate
) -> CustomFieldDefinition:
    values = data.model_dump(exclude_unset=True)
    if "options" in values:
        if field.field_type not in ("select", "multiselect"):
            values.pop("options")
        else:
            values["options"] = _clean_options(values["options"])
            if not values["options"]:
                raise AppError(422, "options_required", "Informe as opções da lista.")
    for key, value in values.items():
        if value is not None:
            setattr(field, key, value.strip() if isinstance(value, str) else value)
    await db.flush()
    return field


# --- Validação dos valores -------------------------------------------------------


def _coerce(field: CustomFieldDefinition, value: Any) -> Any:
    """Converte/valida um valor conforme o tipo do campo. Lança ValueError com mensagem pt-BR."""
    t = field.field_type
    if t == "text":
        return str(value).strip()[:2000]
    if t in ("number", "currency"):
        if isinstance(value, bool):
            raise ValueError("número inválido")
        if isinstance(value, str):
            # aceita "1.234,56" (formato BR) e "1234.56"
            raw = value.strip()
            if "," in raw:
                raw = raw.replace(".", "").replace(",", ".")
            value = raw
        try:
            num = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValueError("número inválido") from exc
        if t == "currency":
            return float(round(num, 2))
        return int(num) if num == num.to_integral_value() else float(num)
    if t == "date":
        if isinstance(value, date):
            return value.isoformat()
        raw = str(value).strip()
        m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", raw)  # 31/12/2026
        if m:
            raw = f"{m[3]}-{m[2]}-{m[1]}"
        try:
            return date.fromisoformat(raw).isoformat()
        except ValueError as exc:
            raise ValueError("data inválida (use AAAA-MM-DD ou DD/MM/AAAA)") from exc
    if t == "boolean":
        if isinstance(value, bool):
            return value
        raw = fold(str(value))
        if raw in ("sim", "s", "true", "1", "yes", "x"):
            return True
        if raw in ("nao", "n", "false", "0", "no", ""):
            return False
        raise ValueError("use sim/não")
    if t == "url":
        url = normalize_url(str(value))
        if not url or not re.match(r"^https?://[^\s/$.?#].[^\s]*$", url):
            raise ValueError("URL inválida")
        return url
    options = field.options or []
    if t == "select":
        raw = str(value).strip()
        match = next((o for o in options if fold(o) == fold(raw)), None)
        if match is None:
            raise ValueError(f"opção inválida: {raw}")
        return match
    if t == "multiselect":
        items = value if isinstance(value, list) else str(value).split(",")
        result = []
        for item in items:
            raw = str(item).strip()
            if not raw:
                continue
            match = next((o for o in options if fold(o) == fold(raw)), None)
            if match is None:
                raise ValueError(f"opção inválida: {raw}")
            if match not in result:
                result.append(match)
        return result
    raise ValueError("tipo desconhecido")


async def validate_values(
    db: AsyncSession,
    entity: str,
    values: dict[str, Any] | None,
    *,
    current: dict[str, Any] | None = None,
    check_required: bool = True,
) -> dict[str, Any]:
    """Mescla `values` sobre `current`, valida cada chave e devolve o dict final.

    Chaves desconhecidas geram erro; valor None/"" apaga o campo.
    """
    definitions = {d.key: d for d in await list_definitions(db, entity)}
    result = dict(current or {})
    errors: dict[str, str] = {}
    for key, value in (values or {}).items():
        field = definitions.get(key)
        if field is None:
            errors[key] = "campo personalizado inexistente"
            continue
        if value is None or value == "" or value == []:
            result.pop(key, None)
            continue
        try:
            result[key] = _coerce(field, value)
        except ValueError as exc:
            errors[key] = str(exc)
    if check_required:
        for key, field in definitions.items():
            if field.required and key not in result:
                errors.setdefault(key, f"“{field.label}” é obrigatório")
    if errors:
        raise AppError(
            422, "invalid_custom_fields", "Revise os campos personalizados.", details=errors
        )
    return result
