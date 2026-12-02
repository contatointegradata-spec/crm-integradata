from dataclasses import asdict
from typing import Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_admin
from app.modules.auth.models import User
from app.modules.contacts.schemas import ContactStatus
from app.modules.conversations import sheet
from app.modules.conversations.sheet import SheetIn, SheetOut
from app.modules.imports import service

router = APIRouter(prefix="/imports", tags=["imports"])


class ImportIn(BaseModel):
    rows: list[dict[str, Any]] = Field(max_length=service.MAX_ROWS)
    dry_run: bool = True
    on_duplicate: service.OnDuplicate = "skip"
    # Aplicados a todas as linhas
    tags: list[str] = Field(default_factory=list, max_length=20)
    status: ContactStatus | None = None
    source: str | None = Field(default=None, max_length=100)


class RowErrorOut(BaseModel):
    row: int
    message: str
    fields: dict[str, str]


class ImportOut(BaseModel):
    total: int
    created: int
    updated: int
    skipped: int
    errors: list[RowErrorOut]
    dry_run: bool


@router.post(
    "/leads-sheet", response_model=SheetOut, summary="Migrar a aba Leads da planilha do n8n"
)
async def import_leads_sheet(
    data: SheetIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)
) -> SheetOut:
    # Declarada antes de "/{entity}" para não cair na rota genérica.
    out = await sheet.import_rows(db, data, user)
    if data.dry_run:
        await db.rollback()
        return out
    await record_audit(
        db,
        action="import.leads_sheet",
        actor=user,
        entity_type="contact",
        changes=sheet.summary_changes(out),
    )
    await db.commit()
    return out


@router.post("/{entity}", response_model=ImportOut, summary="Importar linhas de CSV")
async def import_csv(
    entity: Literal["contacts", "companies"],
    data: ImportIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ImportOut:
    kind: Literal["contact", "company"] = "contact" if entity == "contacts" else "company"
    report = await service.import_rows(
        db,
        kind,
        data.rows,
        actor=user,
        dry_run=data.dry_run,
        on_duplicate=data.on_duplicate,
        tags=data.tags,
        status=data.status,
        source=data.source,
    )
    if data.dry_run:
        await db.rollback()
    else:
        await record_audit(
            db,
            action=f"{kind}.imported",
            actor=user,
            entity_type=kind,
            changes={k: v for k, v in asdict(report).items() if k != "errors"},
        )
        await db.commit()
    return ImportOut.model_validate(asdict(report))
