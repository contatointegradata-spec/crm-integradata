import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import apply_changes
from app.core.csv_export import csv_response
from app.core.db import get_db
from app.core.errors import AppError
from app.core.pagination import Page
from app.modules.activities.schemas import ActivityOut
from app.modules.activities.service import timeline
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_admin
from app.modules.auth.models import User
from app.modules.contracts import render, service
from app.modules.contracts.models import Contract, ContractClause, ContractTemplate, ContractVersion
from app.modules.contracts.schemas import (
    AlertsRunOut,
    ClauseIn,
    ClauseOut,
    ClauseUpdate,
    ContractIn,
    ContractListOut,
    ContractOut,
    ContractSort,
    ContractStatus,
    ContractUpdate,
    InstallmentIn,
    InstallmentOut,
    InstallmentUpdate,
    StatusIn,
    TemplateIn,
    TemplateOut,
    TemplateUpdate,
    VariableOut,
    VersionOut,
)

router = APIRouter(tags=["contracts"])


# --- Templates, cláusulas e variáveis ---------------------------------------------------------


@router.get("/contract-variables", response_model=list[VariableOut], summary="Variáveis do editor")
async def variables(_: User = Depends(get_current_user)) -> list[VariableOut]:
    return [VariableOut(key=k, label=v) for k, v in render.VARIABLES.items()]


@router.get("/contract-templates", response_model=list[TemplateOut])
async def list_templates(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[TemplateOut]:
    stmt = (
        select(ContractTemplate)
        .where(ContractTemplate.deleted_at.is_(None))
        .order_by(ContractTemplate.name)
    )
    return [TemplateOut.model_validate(t) for t in (await db.execute(stmt)).scalars()]


async def _template(db: AsyncSession, template_id: uuid.UUID) -> ContractTemplate:
    t = await db.get(ContractTemplate, template_id)
    if not t or t.deleted_at is not None:
        raise AppError(404, "not_found", "Template não encontrado.")
    return t


@router.post("/contract-templates", response_model=TemplateOut, status_code=201)
async def create_template(
    data: TemplateIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> TemplateOut:
    t = ContractTemplate(**data.model_dump())
    t.body_html = render.sanitize_html(t.body_html)
    db.add(t)
    await db.flush()
    await record_audit(
        db,
        action="contract_template.created",
        actor=user,
        entity_type="contract_template",
        entity_id=t.id,
    )
    await db.commit()
    return TemplateOut.model_validate(t)


@router.post("/contract-templates/starter", response_model=TemplateOut, status_code=201)
async def create_starter_template(
    db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> TemplateOut:
    """Cria um modelo inicial de prestação de serviços (revise com seu jurídico)."""
    from pathlib import Path

    body = (Path(__file__).parent / "starter_template.html").read_text(encoding="utf-8")
    t = ContractTemplate(
        name="Prestação de serviços (modelo inicial)",
        description="Modelo genérico com as principais variáveis. Revise antes de usar.",
        contract_type="recurring",
        body_html=render.sanitize_html(body),
    )
    db.add(t)
    await db.flush()
    await record_audit(
        db,
        action="contract_template.created",
        actor=user,
        entity_type="contract_template",
        entity_id=t.id,
    )
    await db.commit()
    return TemplateOut.model_validate(t)


@router.get("/contract-templates/{template_id}", response_model=TemplateOut)
async def get_template(
    template_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> TemplateOut:
    return TemplateOut.model_validate(await _template(db, template_id))


@router.patch("/contract-templates/{template_id}", response_model=TemplateOut)
async def update_template(
    template_id: uuid.UUID,
    data: TemplateUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TemplateOut:
    t = await _template(db, template_id)
    values = data.model_dump(exclude_unset=True)
    if values.get("name") is None:
        values.pop("name", None)
    if values.get("body_html") is not None:
        values["body_html"] = render.sanitize_html(values["body_html"])
    elif "body_html" in values:
        values.pop("body_html")
    changes = apply_changes(t, values)
    if changes:
        await record_audit(
            db,
            action="contract_template.updated",
            actor=user,
            entity_type="contract_template",
            entity_id=t.id,
            changes={k: v for k, v in changes.items() if k != "body_html"},
        )
    await db.commit()
    await db.refresh(t)
    return TemplateOut.model_validate(t)


@router.delete("/contract-templates/{template_id}", status_code=204)
async def delete_template(
    template_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    t = await _template(db, template_id)
    t.deleted_at = datetime.now(UTC)  # contratos já gerados guardam o próprio texto
    await record_audit(
        db,
        action="contract_template.deleted",
        actor=user,
        entity_type="contract_template",
        entity_id=t.id,
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/contract-clauses", response_model=list[ClauseOut])
async def list_clauses(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[ClauseOut]:
    stmt = (
        select(ContractClause)
        .where(ContractClause.deleted_at.is_(None))
        .order_by(ContractClause.title)
    )
    return [ClauseOut.model_validate(c) for c in (await db.execute(stmt)).scalars()]


async def _clause(db: AsyncSession, clause_id: uuid.UUID) -> ContractClause:
    c = await db.get(ContractClause, clause_id)
    if not c or c.deleted_at is not None:
        raise AppError(404, "not_found", "Cláusula não encontrada.")
    return c


@router.post("/contract-clauses", response_model=ClauseOut, status_code=201)
async def create_clause(
    data: ClauseIn, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> ClauseOut:
    c = ContractClause(title=data.title, body_html=render.sanitize_html(data.body_html))
    db.add(c)
    await db.commit()
    return ClauseOut.model_validate(c)


@router.patch("/contract-clauses/{clause_id}", response_model=ClauseOut)
async def update_clause(
    clause_id: uuid.UUID,
    data: ClauseUpdate,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ClauseOut:
    c = await _clause(db, clause_id)
    if data.title:
        c.title = data.title
    if data.body_html is not None:
        c.body_html = render.sanitize_html(data.body_html)
    await db.commit()
    await db.refresh(c)
    return ClauseOut.model_validate(c)


@router.delete("/contract-clauses/{clause_id}", status_code=204)
async def delete_clause(
    clause_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> Response:
    c = await _clause(db, clause_id)
    c.deleted_at = datetime.now(UTC)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Contratos -------------------------------------------------------------------------------


def filters_dep(
    q: str | None = Query(default=None, max_length=200),
    status: list[ContractStatus] = Query(default_factory=list),
    contract_type: str | None = None,
    contact_id: uuid.UUID | None = None,
    company_id: uuid.UUID | None = None,
    opportunity_id: uuid.UUID | None = None,
    expiring_days: int | None = Query(default=None, ge=0, le=365),
) -> service.ContractFilters:
    return service.ContractFilters(
        q=q,
        status=list(status),
        contract_type=contract_type,
        contact_id=contact_id,
        company_id=company_id,
        opportunity_id=opportunity_id,
        expiring_days=expiring_days,
    )


def _list_out(c: Contract) -> ContractListOut:
    out = ContractListOut.model_validate(c)
    out.days_to_end = service.days_to_end(c)
    return out


def _out(c: Contract) -> ContractOut:
    out = ContractOut.model_validate(c)
    out.days_to_end = service.days_to_end(c)
    out.missing_variables = render.missing_variables(c.body_html)
    out.allowed_status = list(service.TRANSITIONS[c.status])
    for inst_out, inst in zip(out.installments, c.installments, strict=True):
        inst_out.is_overdue = service.installment_overdue(inst)
    return out


@router.get("/contracts", response_model=list[ContractListOut], summary="Listar contratos")
async def list_contracts(
    filters: service.ContractFilters = Depends(filters_dep),
    sort: ContractSort = "-created_at",
    limit: int = Query(default=500, ge=1, le=2000),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[ContractListOut]:
    return [_list_out(c) for c in await service.list_contracts(db, filters, sort=sort, limit=limit)]


@router.get("/contracts/export.csv", summary="Exportar contratos (CSV)")
async def export_contracts(
    filters: service.ContractFilters = Depends(filters_dep),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    contracts = await service.list_contracts(db, filters, sort="number", limit=10000)
    header = [
        "numero",
        "titulo",
        "tipo",
        "status",
        "cliente",
        "empresa",
        "valor",
        "valor_mensal",
        "inicio",
        "fim",
        "renovacao_automatica",
        "reajuste",
        "forma_pagamento",
        "criado_em",
    ]
    rows = [
        [
            c.number,
            c.title,
            render.TYPE_LABELS.get(c.contract_type),
            service.STATUS_LABELS[c.status],
            c.contact.name if c.contact else None,
            c.company.name if c.company else None,
            float(c.value) if c.value is not None else None,
            float(c.monthly_value) if c.monthly_value is not None else None,
            c.start_date,
            c.end_date,
            c.auto_renew,
            render.INDEX_LABELS.get(c.readjustment_index),
            render.PAYMENT_LABELS.get(c.payment_method or ""),
            c.created_at,
        ]
        for c in contracts
    ]
    await record_audit(db, action="contract.exported", actor=user, changes={"rows": len(rows)})
    await db.commit()
    return csv_response("contratos.csv", header, rows)


@router.post("/contracts/alerts/run", response_model=AlertsRunOut, summary="Rodar alertas agora")
async def run_alerts(
    db: AsyncSession = Depends(get_db), _: User = Depends(require_admin)
) -> AlertsRunOut:
    # Normalmente roda sozinho todo dia (worker ARQ). Este botão é para testar/forçar.
    result = await service.run_alerts(db)
    await db.commit()
    return AlertsRunOut(**result)


@router.post("/contracts", response_model=ContractOut, status_code=201, summary="Criar contrato")
async def create_contract(
    data: ContractIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> ContractOut:
    c = await service.create_contract(db, data, user)
    await record_audit(
        db, action="contract.created", actor=user, entity_type="contract", entity_id=c.id
    )
    await db.commit()
    await db.refresh(c)
    return _out(c)


@router.get("/contracts/{contract_id}", response_model=ContractOut, summary="Detalhe")
async def get_contract(
    contract_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> ContractOut:
    return _out(await service.get_contract(db, contract_id))


@router.patch("/contracts/{contract_id}", response_model=ContractOut, summary="Editar")
async def update_contract(
    contract_id: uuid.UUID,
    data: ContractUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContractOut:
    c = await service.get_contract(db, contract_id)
    changes = await service.update_contract(db, c, data, user)
    if changes:
        await record_audit(
            db,
            action="contract.updated",
            actor=user,
            entity_type="contract",
            entity_id=c.id,
            changes=changes,
        )
    await db.commit()
    await db.refresh(c)
    return _out(c)


@router.post("/contracts/{contract_id}/status", response_model=ContractOut, summary="Mudar status")
async def change_status(
    contract_id: uuid.UUID,
    data: StatusIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContractOut:
    c = await service.get_contract(db, contract_id)
    old = c.status
    await service.change_status(db, c, data.status, user, data.reason)
    await record_audit(
        db,
        action="contract.status_changed",
        actor=user,
        entity_type="contract",
        entity_id=c.id,
        changes={"status": {"de": old, "para": data.status}, "reason": data.reason},
    )
    await db.commit()
    await db.refresh(c)
    return _out(c)


@router.post("/contracts/{contract_id}/render", response_model=ContractOut, summary="Refazer texto")
async def rerender(
    contract_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContractOut:
    c = await service.get_contract(db, contract_id)
    await service.rerender(db, c, user)
    await db.commit()
    await db.refresh(c)
    return _out(c)


@router.get("/contracts/{contract_id}/pdf", summary="Baixar PDF")
async def contract_pdf(
    contract_id: uuid.UUID,
    download: bool = True,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    c = await service.get_contract(db, contract_id)
    pdf = render.to_pdf(c)
    await record_audit(
        db, action="contract.pdf", actor=user, entity_type="contract", entity_id=c.id
    )
    await db.commit()
    disposition = "attachment" if download else "inline"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disposition}; filename="{c.number}.pdf"'},
    )


@router.get("/contracts/{contract_id}/versions", response_model=list[VersionOut])
async def contract_versions(
    contract_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[VersionOut]:
    await service.get_contract(db, contract_id)
    stmt = (
        select(ContractVersion)
        .where(ContractVersion.contract_id == contract_id)
        .order_by(ContractVersion.version.desc())
    )
    return [VersionOut.model_validate(v) for v in (await db.execute(stmt)).scalars()]


@router.get("/contracts/{contract_id}/timeline", response_model=Page[ActivityOut])
async def contract_timeline(
    contract_id: uuid.UUID,
    cursor: str | None = None,
    limit: int = Query(default=30, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Page[ActivityOut]:
    await service.get_contract(db, contract_id)
    items, next_cursor = await timeline(db, contract_id=contract_id, cursor=cursor, limit=limit)
    return Page(items=[ActivityOut.model_validate(a) for a in items], next_cursor=next_cursor)


@router.delete("/contracts/{contract_id}", status_code=204, summary="Excluir rascunho")
async def delete_contract(
    contract_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    c = await service.get_contract(db, contract_id)
    if c.status not in ("draft", "canceled"):
        raise AppError(
            409, "contract_locked", "Só rascunhos e cancelados podem ser excluídos. Cancele antes."
        )
    c.deleted_at = datetime.now(UTC)
    await record_audit(
        db, action="contract.deleted", actor=user, entity_type="contract", entity_id=c.id
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Parcelas ---------------------------------------------------------------------------------


@router.post("/contracts/{contract_id}/installments/generate", response_model=ContractOut)
async def generate_installments(
    contract_id: uuid.UUID,
    replace: bool = False,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ContractOut:
    c = await service.get_contract(db, contract_id)
    n = await service.generate_installments(db, c, replace=replace)
    await record_audit(
        db,
        action="contract.installments_generated",
        actor=user,
        entity_type="contract",
        entity_id=c.id,
        changes={"count": n},
    )
    await db.commit()
    await db.refresh(c)
    return _out(c)


@router.post("/contracts/{contract_id}/installments", response_model=ContractOut, status_code=201)
async def add_installment(
    contract_id: uuid.UUID,
    data: InstallmentIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ContractOut:
    c = await service.get_contract(db, contract_id)
    await service.add_installment(db, c, data.due_date, data.amount, data.notes)
    await db.commit()
    await db.refresh(c)
    return _out(c)


@router.patch("/installments/{installment_id}", response_model=InstallmentOut)
async def update_installment(
    installment_id: uuid.UUID,
    data: InstallmentUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> InstallmentOut:
    inst = await service.get_installment(db, installment_id)
    changes = await service.update_installment(db, inst, data)
    if changes:
        await record_audit(
            db,
            action="installment.updated",
            actor=user,
            entity_type="installment",
            entity_id=inst.id,
            changes=changes,
        )
    await db.commit()
    out = InstallmentOut.model_validate(inst)
    out.is_overdue = service.installment_overdue(inst)
    return out


@router.delete("/installments/{installment_id}", status_code=204)
async def delete_installment(
    installment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    inst = await service.get_installment(db, installment_id)
    if inst.status == "paid":
        raise AppError(409, "installment_paid", "Parcela paga não pode ser excluída.")
    await db.delete(inst)
    await record_audit(
        db, action="installment.deleted", actor=user, entity_type="installment", entity_id=inst.id
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
