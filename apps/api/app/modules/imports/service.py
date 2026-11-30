"""Importação de CSV.

O navegador lê o arquivo e o usuário mapeia as colunas; a API recebe as linhas já com
os nomes de campo do CRM (ex.: {"name": "Ana", "email": "ana@x.com", "tags": "vip, sp"}).

- `dry_run=True` (pré-visualização): valida tudo e devolve o relatório, sem gravar.
- Cada linha roda num SAVEPOINT: um erro numa linha não derruba as outras.
- Duplicados (mesmo e-mail/telefone; CNPJ nas empresas): pular, atualizar ou criar mesmo assim.
"""

import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.text import fold
from app.modules.auth.models import User
from app.modules.companies import service as companies
from app.modules.companies.schemas import CompanyIn, CompanyUpdate
from app.modules.contacts import service as contacts
from app.modules.contacts.schemas import STATUS_LABELS, ContactIn, ContactUpdate
from app.modules.tags.service import resolve_tags

OnDuplicate = Literal["skip", "update", "create"]
MAX_ROWS = 5000

_TRUE = {"sim", "s", "x", "true", "1", "yes", "y"}
_STATUS_BY_LABEL = (
    {fold(label): key for key, label in STATUS_LABELS.items()}
    | {k: k for k in STATUS_LABELS}
    | {"cliente ativo": "customer", "ex cliente": "former_customer", "parceira": "partner"}
)
_SIZE_BY_LABEL = {
    "mei": "mei",
    "me": "me",
    "microempresa": "me",
    "epp": "epp",
    "pequeno porte": "epp",
    "medio": "medio",
    "media": "medio",
    "grande": "grande",
}


@dataclass
class RowError:
    row: int  # número da linha na planilha (1 = primeira linha de dados)
    message: str
    fields: dict[str, str] = field(default_factory=dict)


@dataclass
class ImportReport:
    total: int = 0
    created: int = 0
    updated: int = 0
    skipped: int = 0
    errors: list[RowError] = field(default_factory=list)
    dry_run: bool = True


def _split(value: str | None) -> list[str]:
    if not value:
        return []
    return [p.strip() for p in str(value).replace(";", ",").split(",") if p.strip()]


def _custom(row: dict[str, Any]) -> dict[str, Any] | None:
    cf = {k[3:]: v for k, v in row.items() if k.startswith("cf_") and v not in (None, "")}
    return cf or None


# Campo do schema -> nome da coluna mapeada no CSV (para o erro apontar a coluna certa)
_FIELD_TO_COLUMN = {"emails.email": "email", "phones.phone": "phone", "company_name": "company"}


def _errors_from_validation(exc: ValidationError) -> dict[str, str]:
    result = {}
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"] if not isinstance(p, int)) or "linha"
        result[_FIELD_TO_COLUMN.get(loc, loc)] = str(err["msg"]).removeprefix("Value error, ")
    return result


def _contact_payload(row: dict[str, Any], status: str | None, source: str | None) -> dict[str, Any]:
    emails = [{"email": e} for e in _split(row.get("email"))]
    emails += [{"email": e} for e in _split(row.get("email2"))]
    phones = []
    whatsapp_flag = str(row.get("whatsapp") or "").strip()
    if row.get("phone"):
        phones.append({"phone": row["phone"], "is_whatsapp": fold(whatsapp_flag) in _TRUE})
    # Coluna "whatsapp" com número (e não "sim/não") vira um telefone com WhatsApp.
    if whatsapp_flag and any(ch.isdigit() for ch in whatsapp_flag) and len(whatsapp_flag) > 6:
        phones.append({"phone": whatsapp_flag, "is_whatsapp": True})
    if row.get("phone2"):
        phones.append({"phone": row["phone2"]})
    raw_status = fold(row.get("status") or "")
    mapped_status = _STATUS_BY_LABEL.get(raw_status) if raw_status else None
    if raw_status and not mapped_status:
        raise AppError(422, "invalid_status", f"Status desconhecido: {row.get('status')}")
    payload: dict[str, Any] = {
        "name": row.get("name"),
        "job_title": row.get("job_title"),
        "company_name": row.get("company"),
        "city": row.get("city"),
        "state": row.get("state"),
        "source": row.get("source") or source,
        "notes": row.get("notes"),
        "emails": emails,
        "phones": phones,
        "custom_fields": _custom(row),
    }
    if mapped_status or status:
        payload["status"] = mapped_status or status
    return payload


def _company_payload(row: dict[str, Any], source: str | None) -> dict[str, Any]:
    size = fold(row.get("size") or "")
    if size and size not in _SIZE_BY_LABEL:
        raise AppError(422, "invalid_size", f"Porte desconhecido: {row.get('size')}")
    return {
        "name": row.get("name") or row.get("legal_name"),
        "legal_name": row.get("legal_name"),
        "cnpj": row.get("cnpj"),
        "email": row.get("email"),
        "phone": row.get("phone"),
        "website": row.get("website"),
        "instagram": row.get("instagram"),
        "segment": row.get("segment"),
        "size": _SIZE_BY_LABEL.get(size) if size else None,
        "address": row.get("address"),
        "city": row.get("city"),
        "state": row.get("state"),
        "zip_code": row.get("zip_code"),
        "source": row.get("source") or source,
        "notes": row.get("notes"),
        "custom_fields": _custom(row),
    }


async def import_rows(
    db: AsyncSession,
    entity: Literal["contact", "company"],
    rows: list[dict[str, Any]],
    *,
    actor: User,
    dry_run: bool,
    on_duplicate: OnDuplicate,
    tags: list[str],
    status: str | None,
    source: str | None,
) -> ImportReport:
    if len(rows) > MAX_ROWS:
        raise AppError(422, "too_many_rows", f"Importe no máximo {MAX_ROWS} linhas por vez.")
    report = ImportReport(total=len(rows), dry_run=dry_run)
    default_tags = await resolve_tags(db, names=tags) if tags else []

    for index, raw in enumerate(rows, start=1):
        row = {k: (str(v).strip() if v is not None else None) for k, v in raw.items()}
        row = {k: (v or None) for k, v in row.items()}
        savepoint = await db.begin_nested()
        try:
            row_tags = default_tags + await resolve_tags(db, names=_split(row.get("tags")))
            tag_ids = list(dict.fromkeys(t.id for t in row_tags))
            if entity == "contact":
                result = await _import_contact(
                    db, row, actor, on_duplicate, tag_ids, status, source
                )
            else:
                result = await _import_company(db, row, actor, on_duplicate, tag_ids, source)
            await savepoint.commit()
            setattr(report, result, getattr(report, result) + 1)
        except ValidationError as exc:
            await savepoint.rollback()
            report.errors.append(RowError(index, "Dados inválidos", _errors_from_validation(exc)))
        except AppError as exc:
            await savepoint.rollback()
            fields = (
                exc.details
                if isinstance(exc.details, dict) and exc.code == "invalid_custom_fields"
                else {}
            )
            report.errors.append(
                RowError(index, exc.message, {str(k): str(v) for k, v in fields.items()})
            )
    return report


async def _import_contact(
    db: AsyncSession,
    row: dict[str, Any],
    actor: User,
    on_duplicate: OnDuplicate,
    tag_ids: list[uuid.UUID],
    status: str | None,
    source: str | None,
) -> str:
    payload = _contact_payload(row, status, source)
    data = ContactIn.model_validate({**payload, "tag_ids": tag_ids})
    existing = await contacts.find_by_emails_or_phones(
        db,
        [e.email for e in data.emails or [] if e.email],
        [p.phone for p in data.phones or [] if p.phone],
    )
    if existing and on_duplicate == "skip":
        return "skipped"
    if existing and on_duplicate == "update":
        target = existing[0]
        update_values = {k: v for k, v in payload.items() if v not in (None, [], "")}
        # Na atualização, e-mails/telefones/tags são somados aos que já existem.
        update_values["emails"] = [
            {"email": e.email, "label": e.label, "is_primary": e.is_primary} for e in target.emails
        ] + list(payload["emails"])
        update_values["phones"] = [
            {
                "phone": p.phone,
                "label": p.label,
                "is_whatsapp": p.is_whatsapp,
                "is_primary": p.is_primary,
            }
            for p in target.phones
        ] + list(payload["phones"])
        update_values["tag_ids"] = list(dict.fromkeys([t.id for t in target.tags] + tag_ids))
        await contacts.update_contact(
            db, target, ContactUpdate.model_validate(update_values), actor
        )
        return "updated"
    await contacts.create_contact(db, data, actor, allow_duplicate=True)
    return "created"


async def _import_company(
    db: AsyncSession,
    row: dict[str, Any],
    actor: User,
    on_duplicate: OnDuplicate,
    tag_ids: list[uuid.UUID],
    source: str | None,
) -> str:
    payload = _company_payload(row, source)
    data = CompanyIn.model_validate({**payload, "tag_ids": tag_ids})
    existing = await companies.find_by_cnpj(db, data.cnpj) if data.cnpj else None
    if existing and on_duplicate == "skip":
        return "skipped"
    if existing and on_duplicate == "update":
        update_values = {k: v for k, v in payload.items() if v not in (None, "")}
        update_values["tag_ids"] = list(dict.fromkeys([t.id for t in existing.tags] + tag_ids))
        await companies.update_company(db, existing, CompanyUpdate.model_validate(update_values))
        return "updated"
    if existing:  # "create" com CNPJ repetido não é permitido (CNPJ é único)
        raise AppError(409, "duplicate_cnpj", f"CNPJ já cadastrado: {existing.name}.")
    await companies.create_company(db, data, actor)
    return "created"
