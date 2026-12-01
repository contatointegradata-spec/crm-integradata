"""Regras dos contratos: numeração, criação (a partir de template/oportunidade), fluxo de
status, versões do texto, parcelas e alertas de vencimento/reajuste."""

import calendar
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.crud import apply_changes
from app.core.errors import AppError
from app.core.money import brl, q, split_amount
from app.core.text import fold
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.companies.service import apply_text_search, get_company
from app.modules.contacts.service import get_contact
from app.modules.contracts import render
from app.modules.contracts.models import (
    Contract,
    ContractAlert,
    ContractCounter,
    ContractTemplate,
    ContractVersion,
    Installment,
)
from app.modules.contracts.schemas import ContractIn, ContractUpdate, InstallmentUpdate
from app.modules.custom_fields.service import validate_values
from app.modules.tasks.models import Task

STATUS_LABELS = {
    "draft": "Rascunho",
    "sent": "Enviado",
    "signed": "Assinado",
    "active": "Ativo",
    "renewing": "Em renovação",
    "ended": "Encerrado",
    "canceled": "Cancelado",
}
# Próximos status permitidos a partir de cada status.
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("sent", "signed", "canceled"),
    "sent": ("draft", "signed", "canceled"),
    "signed": ("active", "canceled"),
    "active": ("renewing", "ended", "canceled"),
    "renewing": ("active", "ended", "canceled"),
    "ended": (),
    "canceled": (),
}
# Status em que o contrato vale (conta no MRR e recebe alertas)
LIVE = ("active", "renewing")
# Texto editável só antes da assinatura
EDITABLE = ("draft", "sent")
ALERT_DAYS = (30, 15, 7)


def add_months(d: date, months: int) -> date:
    month = d.month - 1 + months
    year = d.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def build_search_text(c: Contract) -> str:
    parts: list[str | None] = [c.number, c.title]
    if c.contact:
        parts.append(c.contact.name)
    if c.company:
        parts += [c.company.name, c.company.legal_name, c.company.cnpj]
    return fold(" ".join(p for p in parts if p))


def days_to_end(c: Contract) -> int | None:
    return (c.end_date - today_local()).days if c.end_date else None


# --- Consulta ---------------------------------------------------------------------------


@dataclass
class ContractFilters:
    q: str | None = None
    status: list[str] | None = None
    contract_type: str | None = None
    contact_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    opportunity_id: uuid.UUID | None = None
    expiring_days: int | None = None


def filtered_query(f: ContractFilters) -> Select[Any]:
    stmt = select(Contract).where(Contract.deleted_at.is_(None))
    stmt = apply_text_search(stmt, Contract.search_text, f.q)
    if f.status:
        stmt = stmt.where(Contract.status.in_(f.status))
    for attr in ("contract_type", "contact_id", "company_id", "opportunity_id"):
        value = getattr(f, attr)
        if value:
            stmt = stmt.where(getattr(Contract, attr) == value)
    if f.expiring_days is not None:
        today = today_local()
        stmt = stmt.where(
            Contract.status.in_(LIVE),
            Contract.end_date.is_not(None),
            Contract.end_date <= today + timedelta(days=f.expiring_days),
        )
    return stmt


async def list_contracts(
    db: AsyncSession, f: ContractFilters, *, sort: str, limit: int
) -> list[Contract]:
    col = {
        "created_at": Contract.created_at,
        "end_date": Contract.end_date,
        "number": Contract.number,
    }[sort.lstrip("-")]
    order = col.desc().nulls_last() if sort.startswith("-") else col.asc().nulls_last()
    stmt = filtered_query(f).order_by(order, Contract.id).limit(limit)
    return list((await db.execute(stmt)).scalars())


async def get_contract(db: AsyncSession, contract_id: uuid.UUID) -> Contract:
    contract = await db.get(Contract, contract_id)
    if not contract or contract.deleted_at is not None:
        raise AppError(404, "not_found", "Contrato não encontrado.")
    return contract


# --- Criação -----------------------------------------------------------------------------


async def next_number(db: AsyncSession) -> str:
    """INT-<ano>-<sequência>. A linha do contador fica travada até o commit (FOR UPDATE),
    então dois contratos criados ao mesmo tempo não pegam o mesmo número."""
    year = today_local().year
    counter = (
        await db.execute(
            select(ContractCounter).where(ContractCounter.year == year).with_for_update()
        )
    ).scalar_one_or_none()
    if counter is None:
        counter = ContractCounter(year=year, last_number=0)
        db.add(counter)
    counter.last_number += 1
    await db.flush()
    return f"INT-{year}-{counter.last_number:04d}"


async def _check_links(db: AsyncSession, values: dict[str, Any]) -> None:
    if values.get("contact_id"):
        contact = await get_contact(db, values["contact_id"])
        if not values.get("company_id") and contact.company_id:
            values["company_id"] = contact.company_id
    if values.get("company_id"):
        await get_company(db, values["company_id"])
    if values.get("owner_id") and not await db.get(User, values["owner_id"]):
        raise AppError(422, "invalid_owner", "Responsável não encontrado.")


def _validate_dates(c: Contract) -> None:
    if c.start_date and c.end_date and c.end_date < c.start_date:
        raise AppError(422, "invalid_dates", "O fim da vigência é antes do início.")


async def _save_version(db: AsyncSession, c: Contract, actor: User | None) -> None:
    db.add(
        ContractVersion(
            contract_id=c.id,
            version=c.version,
            body_html=c.body_html,
            author_id=actor.id if actor else None,
            created_at=datetime.now(UTC),
        )
    )


async def create_contract(db: AsyncSession, data: ContractIn, actor: User) -> Contract:
    values = data.model_dump(
        exclude={"template_id", "opportunity_id", "custom_fields", "title"}, exclude_none=True
    )
    opp = None
    if data.opportunity_id:
        from app.modules.opportunities.service import get_opportunity

        opp = await get_opportunity(db, data.opportunity_id)
        # Herda da oportunidade o que não veio preenchido
        values.setdefault("contact_id", opp.contact_id)
        values.setdefault("company_id", opp.company_id)
        values.setdefault("value", opp.value)
        values.setdefault("monthly_value", opp.mrr)
        if "contract_type" not in values and opp.mrr and not opp.value:
            values["contract_type"] = "recurring"
        values = {k: v for k, v in values.items() if v is not None}
    template = None
    if data.template_id:
        template = await db.get(ContractTemplate, data.template_id)
        if not template or template.deleted_at is not None:
            raise AppError(422, "invalid_template", "Template não encontrado.")
        if "contract_type" not in values and template.contract_type:
            values["contract_type"] = template.contract_type
    values.setdefault("contract_type", "fixed_project")
    values.setdefault("readjustment_index", "none")
    values.setdefault("auto_renew", False)
    values.setdefault("renewal_months", 12)
    values.setdefault("owner_id", actor.id)
    values.setdefault("start_date", today_local())
    await _check_links(db, values)

    # O título definitivo depende do cliente (carregado após o flush); "Contrato" é provisório.
    contract = Contract(
        **values, number=await next_number(db), status="draft", version=1, title="Contrato"
    )
    contract.custom_fields = await validate_values(db, "contract", data.custom_fields)
    _validate_dates(contract)
    if (
        contract.readjustment_index != "none"
        and not contract.next_readjustment_date
        and contract.start_date
    ):
        contract.next_readjustment_date = add_months(contract.start_date, 12)
    db.add(contract)
    await db.flush()
    # Carrega as relações agora (async não permite carregar "sob demanda" depois).
    await db.refresh(contract, ["contact", "company", "opportunity", "owner", "installments"])

    client = (
        contract.company.name
        if contract.company
        else (contract.contact.name if contract.contact else "")
    )
    contract.title = data.title or (
        f"Contrato de {render.TYPE_LABELS[contract.contract_type].lower()}"
        + (f" — {client}" if client else "")
    )
    contract.body_html = (
        render.render(template.body_html, render.context_for(contract)) if template else ""
    )
    contract.template_id = template.id if template else None
    contract.opportunity_id = opp.id if opp else None
    contract.search_text = build_search_text(contract)
    await _save_version(db, contract, actor)
    await log_system_event(
        db,
        f"Contrato {contract.number} criado: {contract.title}",
        contact_id=contract.contact_id,
        company_id=contract.company_id,
        opportunity_id=contract.opportunity_id,
        contract_id=contract.id,
        actor=actor,
    )
    return contract


async def update_contract(
    db: AsyncSession, c: Contract, data: ContractUpdate, actor: User
) -> dict[str, Any]:
    values = data.model_dump(exclude_unset=True, exclude={"custom_fields", "body_html"})
    for required in (
        "title",
        "contract_type",
        "auto_renew",
        "renewal_months",
        "readjustment_index",
    ):
        if required in values and values[required] is None:
            values.pop(required)
    await _check_links(db, values)
    changes = apply_changes(c, values)
    _validate_dates(c)
    if data.custom_fields is not None:
        cf = await validate_values(db, "contract", data.custom_fields, current=c.custom_fields)
        changes.update(apply_changes(c, {"custom_fields": cf}))
    if data.body_html is not None:
        clean = render.sanitize_html(data.body_html)
        if clean != c.body_html:
            if c.status not in EDITABLE:
                raise AppError(
                    409, "contract_locked", "O texto só pode ser editado antes da assinatura."
                )
            c.body_html = clean
            c.version += 1
            await _save_version(db, c, actor)
            changes["body_html"] = {"para": f"versão {c.version}"}
    await db.flush()
    await db.refresh(c, ["contact", "company", "opportunity", "owner"])
    c.search_text = build_search_text(c)
    return changes


async def rerender(db: AsyncSession, c: Contract, actor: User) -> None:
    """Aplica de novo o template com os dados atuais (ex.: depois de corrigir o CNPJ)."""
    if c.status not in EDITABLE:
        raise AppError(409, "contract_locked", "O texto só pode ser refeito antes da assinatura.")
    template = await db.get(ContractTemplate, c.template_id) if c.template_id else None
    if not template:
        raise AppError(422, "no_template", "Este contrato não foi criado a partir de um template.")
    await db.refresh(c, ["contact", "company"])
    c.body_html = render.render(template.body_html, render.context_for(c))
    c.version += 1
    await _save_version(db, c, actor)
    await db.flush()


# --- Status ------------------------------------------------------------------------------


async def change_status(
    db: AsyncSession, c: Contract, new_status: str, actor: User, reason: str | None = None
) -> None:
    if new_status == c.status:
        return
    if new_status not in TRANSITIONS[c.status]:
        raise AppError(
            409,
            "invalid_transition",
            f"Não dá para mudar de “{STATUS_LABELS[c.status]}” para “{STATUS_LABELS[new_status]}”.",
        )
    if new_status == "canceled" and not reason:
        raise AppError(422, "reason_required", "Informe o motivo do cancelamento.")
    now = datetime.now(UTC)
    old = c.status
    c.status = new_status
    if new_status == "signed":
        c.signed_at = now
    elif new_status == "active":
        c.activated_at = c.activated_at or now
        if not c.installments:
            await generate_installments(db, c)
    elif new_status in ("ended", "canceled"):
        c.ended_at = now
        c.cancel_reason = reason if new_status == "canceled" else c.cancel_reason
        for inst in c.installments:
            if inst.status == "pending" and (
                new_status == "canceled" or inst.due_date > today_local()
            ):
                inst.status = "canceled"
    await log_system_event(
        db,
        f"Contrato {c.number}: {STATUS_LABELS[old]} → {STATUS_LABELS[new_status]}"
        + (f" ({reason})" if reason else ""),
        contact_id=c.contact_id,
        company_id=c.company_id,
        opportunity_id=c.opportunity_id,
        contract_id=c.id,
        actor=actor,
        meta={"from": old, "to": new_status},
    )
    await db.flush()


# --- Parcelas ----------------------------------------------------------------------------


def plan_installments(c: Contract) -> list[tuple[date, Decimal, str | None]]:
    """Calcula as parcelas (vencimento, valor, observação) a partir dos dados do contrato.

    - Valor total (implantação/projeto): dividido em `installments_count` parcelas mensais.
    - Valor mensal (recorrência): uma parcela por mês até o fim da vigência (12 se indeterminado).
    """
    first = c.first_due_date or c.start_date or today_local()
    plan: list[tuple[date, Decimal, str | None]] = []
    if c.value:
        count = c.installments_count or 1
        label = "Implantação" if c.monthly_value else None
        for i, amount in enumerate(split_amount(c.value, count)):
            note = f"{label} {i + 1}/{count}" if label and count > 1 else label
            plan.append((add_months(first, i), amount, note))
    if c.monthly_value:
        start = c.first_due_date or c.start_date or today_local()
        if c.value:  # mensalidade começa depois da implantação
            start = add_months(first, c.installments_count or 1)
        months = 12
        if c.end_date:
            months = max(
                1, (c.end_date.year - start.year) * 12 + c.end_date.month - start.month + 1
            )
        for i in range(months):
            due = add_months(start, i)
            if c.end_date and due > c.end_date:
                break
            plan.append((due, q(c.monthly_value), "Mensalidade"))
    return plan


async def generate_installments(db: AsyncSession, c: Contract, *, replace: bool = False) -> int:
    if any(i.status == "paid" for i in c.installments) and replace:
        raise AppError(
            409, "has_paid_installments", "Há parcelas pagas. Ajuste as parcelas uma a uma."
        )
    if replace:
        c.installments.clear()
        await db.flush()
    elif c.installments:
        raise AppError(409, "installments_exist", "O contrato já tem parcelas.")
    plan = plan_installments(c)
    if not plan:
        raise AppError(422, "no_amount", "Informe o valor total ou o valor mensal do contrato.")
    for n, (due, amount, note) in enumerate(plan, start=1):
        c.installments.append(Installment(number=n, due_date=due, amount=amount, notes=note))
    await db.flush()
    return len(plan)


def _renumber(c: Contract) -> None:
    for n, inst in enumerate(sorted(c.installments, key=lambda i: (i.due_date, i.number)), 1):
        inst.number = n


async def add_installment(
    db: AsyncSession, c: Contract, due: date, amount: Decimal, notes: str | None
) -> Installment:
    inst = Installment(number=len(c.installments) + 1, due_date=due, amount=q(amount), notes=notes)
    c.installments.append(inst)
    _renumber(c)
    await db.flush()
    return inst


async def get_installment(db: AsyncSession, installment_id: uuid.UUID) -> Installment:
    inst = await db.get(Installment, installment_id)
    if not inst:
        raise AppError(404, "not_found", "Parcela não encontrada.")
    return inst


async def update_installment(
    db: AsyncSession, inst: Installment, data: InstallmentUpdate
) -> dict[str, Any]:
    values = data.model_dump(exclude_unset=True)
    status = values.get("status")
    if status == "paid":
        values.setdefault("paid_at", values.get("paid_at") or today_local())
        if not values.get("paid_amount"):
            values["paid_amount"] = inst.amount
    elif status in ("pending", "canceled"):
        values["paid_at"] = None
        values["paid_amount"] = None
    values = {
        k: v for k, v in values.items() if v is not None or k in ("paid_at", "paid_amount", "notes")
    }
    changes = apply_changes(inst, values)
    await db.flush()
    return changes


def installment_overdue(inst: Installment) -> bool:
    return inst.status == "pending" and inst.due_date < today_local()


# --- Alertas (job diário) ----------------------------------------------------------------


async def _alert_task(
    db: AsyncSession, c: Contract, *, kind: str, ref: date, days_left: int, title: str
) -> bool:
    """Cria a tarefa do menor limite atingido (30/15/7 dias) e marca os maiores como feitos.
    Devolve True se criou tarefa nova."""
    reached = [d for d in ALERT_DAYS if days_left <= d]
    if not reached:
        return False
    existing = set(
        (
            await db.execute(
                select(ContractAlert.days_before).where(
                    ContractAlert.contract_id == c.id,
                    ContractAlert.kind == kind,
                    ContractAlert.ref_date == ref,
                )
            )
        ).scalars()
    )
    pending = [d for d in reached if d not in existing]
    if not pending:
        return False
    smallest = min(pending)
    now = datetime.now(UTC)
    task = Task(
        title=title,
        description=f"Contrato {c.number} — {c.title}",
        kind="follow_up",
        priority="high" if smallest <= 7 else "normal",
        status="open",
        due_date=today_local(),
        recurrence="none",
        assignee_id=c.owner_id,
        contact_id=c.contact_id,
        company_id=c.company_id,
        contract_id=c.id,
    )
    db.add(task)
    await db.flush()
    for d in pending:
        db.add(
            ContractAlert(
                contract_id=c.id,
                kind=kind,
                ref_date=ref,
                days_before=d,
                task_id=task.id if d == smallest else None,
                created_at=now,
            )
        )
    await db.flush()
    return True


async def run_alerts(db: AsyncSession, today: date | None = None) -> dict[str, int]:
    """Rotina diária: alertas de vencimento/reajuste, "em renovação", renovação automática
    e encerramento. Idempotente: rodar duas vezes no mesmo dia não duplica tarefas."""
    today = today or today_local()
    result = {"tasks_created": 0, "renewing": 0, "renewed": 0, "ended": 0}
    contracts = list(
        (
            await db.execute(
                select(Contract).where(Contract.deleted_at.is_(None), Contract.status.in_(LIVE))
            )
        ).scalars()
    )
    for c in contracts:
        if c.end_date:
            days_left = (c.end_date - today).days
            if days_left < 0:
                if c.auto_renew:
                    old_end = c.end_date
                    c.end_date = add_months(c.end_date, c.renewal_months)
                    c.status = "active"
                    if c.monthly_value:
                        # Mensalidades do novo período, depois da última já lançada
                        n = len(c.installments)
                        due = c.installments[-1].due_date if c.installments else old_end
                        while True:
                            due = add_months(due, 1)
                            if due > c.end_date:
                                break
                            n += 1
                            c.installments.append(
                                Installment(
                                    number=n,
                                    due_date=due,
                                    amount=q(c.monthly_value),
                                    notes="Mensalidade",
                                )
                            )
                    result["renewed"] += 1
                    await log_system_event(
                        db,
                        f"Contrato {c.number} renovado automaticamente até {c.end_date:%d/%m/%Y}",
                        contact_id=c.contact_id,
                        company_id=c.company_id,
                        contract_id=c.id,
                    )
                else:
                    c.status = "ended"
                    c.ended_at = datetime.now(UTC)
                    result["ended"] += 1
                    await log_system_event(
                        db,
                        f"Contrato {c.number} encerrado (fim da vigência)",
                        contact_id=c.contact_id,
                        company_id=c.company_id,
                        contract_id=c.id,
                    )
                continue
            if days_left <= ALERT_DAYS[0] and c.status == "active":
                c.status = "renewing"
                result["renewing"] += 1
            what = "renova automaticamente" if c.auto_renew else "vence"
            if await _alert_task(
                db,
                c,
                kind="expiration",
                ref=c.end_date,
                days_left=days_left,
                title=f"Contrato {c.number} {what} em {days_left} dia(s) ({c.end_date:%d/%m})",
            ):
                result["tasks_created"] += 1
        if c.next_readjustment_date and c.readjustment_index != "none":
            days_left = (c.next_readjustment_date - today).days
            if days_left < 0:
                c.next_readjustment_date = add_months(c.next_readjustment_date, 12)
                continue
            index = render.INDEX_LABELS.get(c.readjustment_index, "")
            when = f"{c.next_readjustment_date:%d/%m}"
            if await _alert_task(
                db,
                c,
                kind="readjustment",
                ref=c.next_readjustment_date,
                days_left=days_left,
                title=f"Reajuste ({index}) do contrato {c.number} em {when}",
            ):
                result["tasks_created"] += 1
    await db.flush()
    return result


def money_summary(c: Contract) -> str:
    parts = []
    if c.value:
        parts.append(brl(c.value))
    if c.monthly_value:
        parts.append(f"{brl(c.monthly_value)}/mês")
    return " + ".join(parts)
