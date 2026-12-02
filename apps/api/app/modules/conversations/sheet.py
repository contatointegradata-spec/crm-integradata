"""Migração única da planilha "Integradata - CRM" (aba Leads) para o CRM.

O fluxo do n8n "99 - Migrar planilha → CRM" lê a planilha e manda as linhas para
`POST /api/v1/imports/leads-sheet`. Pode rodar de novo sem duplicar: o contato é achado pelo
telefone, a etapa só anda para a frente e a nota de origem leva o id da linha (se já existir,
a linha é pulada). Nenhum follow-up é iniciado: não queremos mandar mensagem a leads antigos
de uma vez só.
"""

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.activities.models import Activity
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.contacts import service as contacts_service
from app.modules.conversations import funnel
from app.modules.conversations import service as conv
from app.modules.opportunities import service as opp_service
from app.modules.opportunities.schemas import OpportunityIn

MAX_ROWS = 2000


class SheetRow(BaseModel):
    row_id: str = Field(min_length=1, max_length=60)  # id/nº da linha na planilha
    phone: str = Field(default="", max_length=40)
    name: str = Field(default="", max_length=200)
    email: str | None = Field(default=None, max_length=200)
    company: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    interest: str | None = Field(default=None, max_length=100)
    status: str = Field(default="NOVO", max_length=40)
    notes: str | None = Field(default=None, max_length=5000)
    source: str | None = Field(default=None, max_length=100)
    date: str | None = Field(default=None, max_length=40)  # como veio da planilha


class SheetIn(BaseModel):
    rows: list[SheetRow] = Field(min_length=1, max_length=MAX_ROWS)
    dry_run: bool = False


class SheetError(BaseModel):
    row_id: str
    message: str


class SheetOut(BaseModel):
    total: int
    created: int
    updated: int
    skipped: int
    by_stage: dict[str, int]
    errors: list[SheetError]
    dry_run: bool


def _marker(row_id: str) -> str:
    return f"Importado da planilha (linha {row_id})"


def stage_for(status: str) -> str:
    key = status.strip().upper().replace(" ", "_").replace("-", "_")
    return funnel.SHEET_STATUS.get(key, funnel.NEW)


async def import_rows(db: AsyncSession, data: SheetIn, actor: User) -> SheetOut:
    out = SheetOut(
        total=len(data.rows),
        created=0,
        updated=0,
        skipped=0,
        by_stage={},
        errors=[],
        dry_run=data.dry_run,
    )
    for row in data.rows:
        try:
            phone = conv.canonical(row.phone)
        except AppError:
            out.errors.append(SheetError(row_id=row.row_id, message="Telefone inválido."))
            continue
        stage_name = stage_for(row.status)
        contact = await conv.find_contact(db, phone)
        if contact is not None and await db.scalar(
            select(Activity.id).where(
                Activity.contact_id == contact.id, Activity.subject == _marker(row.row_id)
            )
        ):
            out.skipped += 1
            continue
        out.by_stage[stage_name] = out.by_stage.get(stage_name, 0) + 1
        if data.dry_run:
            if contact is None:
                out.created += 1
            else:
                out.updated += 1
            continue

        is_new = contact is None
        try:
            async with db.begin_nested():  # uma linha ruim não derruba as outras
                if contact is None:
                    contact = await conv._create_contact(db, phone, row.name or None, actor)
                    contact.source = row.source or "Planilha (n8n)"
                    if row.city:
                        contact.city = row.city[:100]
                    contact.search_text = contacts_service.build_search_text(contact)
                target = await funnel.stage(db, stage_name)
                if target.name != funnel.NEW and contact.status == "lead":
                    contact.status = "prospect"
                opp = await conv.open_opportunity(db, contact)
                interest = (row.interest or "").strip()
                if opp is None:
                    await opp_service.create_opportunity(
                        db,
                        OpportunityIn(
                            title=f"{contact.name} · {interest or 'WhatsApp'}"[:200],
                            contact_id=contact.id,
                            owner_id=actor.id,
                            pipeline_id=target.pipeline_id,
                            stage_id=target.id,
                            products=[interest] if interest else None,
                            source=row.source or "Planilha (n8n)",
                        ),
                        actor,
                    )
                else:
                    if interest and interest not in (opp.products or []):
                        opp.products = [*(opp.products or []), interest]
                    await conv._move_forward(db, opp, target, actor)
                details: list[str] = [f"Status na planilha: {row.status}"]
                for label, value in (
                    ("Empresa", row.company),
                    ("E-mail", row.email),
                    ("Data", row.date),
                    ("Interesse", row.interest),
                    ("Observações", row.notes),
                ):
                    if value:
                        details.append(f"{label}: {value}")
                await log_system_event(
                    db,
                    _marker(row.row_id),
                    kind="note",
                    contact_id=contact.id,
                    body="\n".join(details),
                    meta={"sheet_row": row.row_id},
                )
                contact.last_activity_at = contact.last_activity_at or datetime.now(UTC)
        except AppError as exc:
            out.errors.append(SheetError(row_id=row.row_id, message=exc.message))
            out.by_stage[stage_name] -= 1
            continue
        if is_new:
            out.created += 1
        else:
            out.updated += 1
    await db.flush()
    return out


def summary_changes(out: SheetOut) -> dict[str, Any]:
    return {"created": out.created, "updated": out.updated, "errors": len(out.errors)}
