"""Painel financeiro e comercial: MRR, contratos a vencer, parcelas e receita por mês."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.db import get_db
from app.core.money import q
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User
from app.modules.contracts.models import Contract, Installment
from app.modules.contracts.service import LIVE, add_months
from app.modules.opportunities.service import forecast

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class RevenueMonth(BaseModel):
    month: str  # "2026-12"
    expected: Decimal  # parcelas com vencimento no mês (exceto canceladas)
    received: Decimal  # pago no mês (pela data do pagamento)


class SummaryOut(BaseModel):
    mrr: Decimal
    arr: Decimal
    active_contracts: int
    expiring_30d: int
    overdue_installments: int
    overdue_amount: Decimal
    due_this_month: Decimal
    received_this_month: Decimal
    pipeline_open_value: Decimal
    pipeline_weighted_value: Decimal
    pipeline_open_mrr: Decimal
    won_this_month_value: Decimal
    won_this_month_mrr: Decimal
    revenue_by_month: list[RevenueMonth]


def _month(d: date) -> str:
    return d.strftime("%Y-%m")


@router.get("/summary", response_model=SummaryOut, summary="Resumo (MRR, contratos, receita)")
async def summary(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> SummaryOut:
    today = today_local()
    live = (Contract.deleted_at.is_(None), Contract.status.in_(LIVE))
    mrr = q(
        await db.scalar(select(func.coalesce(func.sum(Contract.monthly_value), 0)).where(*live))
    )
    active = int(await db.scalar(select(func.count()).select_from(Contract).where(*live)) or 0)
    expiring = int(
        await db.scalar(
            select(func.count())
            .select_from(Contract)
            .where(
                *live,
                Contract.end_date.is_not(None),
                Contract.end_date <= today + timedelta(days=30),
            )
        )
        or 0
    )

    # Parcelas de contratos não excluídos, numa janela de 5 meses atrás a 6 à frente.
    first_month = add_months(today.replace(day=1), -5)
    last_month_end = add_months(today.replace(day=1), 7) - timedelta(days=1)
    rows = (
        await db.execute(
            select(Installment)
            .join(Contract, Contract.id == Installment.contract_id)
            .where(Contract.deleted_at.is_(None), Installment.status != "canceled")
        )
    ).scalars()
    expected: dict[str, Decimal] = defaultdict(Decimal)
    received: dict[str, Decimal] = defaultdict(Decimal)
    overdue_n, overdue_amount = 0, Decimal(0)
    for inst in rows:
        if inst.status == "pending" and inst.due_date < today:
            overdue_n += 1
            overdue_amount += inst.amount
        if first_month <= inst.due_date <= last_month_end:
            expected[_month(inst.due_date)] += inst.amount
        if inst.status == "paid" and inst.paid_at and first_month <= inst.paid_at <= last_month_end:
            received[_month(inst.paid_at)] += inst.paid_amount or inst.amount

    months = [_month(add_months(first_month, i)) for i in range(12)]
    fc = await forecast(db, None)
    this_month = _month(today)
    return SummaryOut(
        mrr=mrr,
        arr=q(mrr * 12),
        active_contracts=active,
        expiring_30d=expiring,
        overdue_installments=overdue_n,
        overdue_amount=q(overdue_amount),
        due_this_month=q(expected[this_month]),
        received_this_month=q(received[this_month]),
        pipeline_open_value=fc["open_value"],
        pipeline_weighted_value=fc["weighted_value"],
        pipeline_open_mrr=fc["open_mrr"],
        won_this_month_value=fc["won_this_month_value"],
        won_this_month_mrr=fc["won_this_month_mrr"],
        revenue_by_month=[
            RevenueMonth(month=m, expected=q(expected[m]), received=q(received[m])) for m in months
        ],
    )
