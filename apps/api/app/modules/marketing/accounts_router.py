"""Rotas das contas de marketing (clientes de tráfego): visão geral, relatório e leads."""

import secrets
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_session_admin
from app.modules.auth.models import User
from app.modules.marketing import accounts, reports
from app.modules.marketing.models import MarketingAccount
from app.modules.marketing.schemas import (
    AccountIn,
    AccountOut,
    AccountUpdate,
    ClientLeadOut,
    ReportLinkOut,
)

router = APIRouter(tags=["marketing"])


def _period(date_from: date | None, date_to: date | None) -> tuple[date, date]:
    date_to = date_to or today_local()
    date_from = date_from or date_to - timedelta(days=29)
    if date_from > date_to:
        raise AppError(400, "invalid_period", "A data inicial é depois da final.")
    if (date_to - date_from).days > 366:
        raise AppError(400, "invalid_period", "Escolha um período de até 1 ano.")
    return date_from, date_to


def _report_url(token: str) -> str:
    return f"{get_settings().public_url.rstrip('/')}/api/v1/marketing/report/{token}"


@router.get("/accounts", response_model=list[AccountOut], summary="Contas (Integradata e clientes)")
async def list_accounts(
    date_from: date | None = None,
    date_to: date | None = None,
    archived: bool = False,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[AccountOut]:
    start, end = _period(date_from, date_to)
    rows = await reports.overview(db, start, end, archived=archived)
    await db.commit()  # a conta da casa pode ter sido criada agora
    return [AccountOut(**r) for r in rows]


@router.post("/accounts", response_model=AccountOut, status_code=201, summary="Novo cliente")
async def create_account(
    data: AccountIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> AccountOut:
    account = await accounts.create_account(db, name=data.name, company_id=data.company_id)
    await record_audit(
        db,
        action="marketing.account_created",
        actor=user,
        entity_type="marketing_account",
        entity_id=account.id,
        changes={"name": account.name, "company_id": str(data.company_id or "")},
    )
    await db.commit()
    start, end = _period(None, None)
    return AccountOut(**await reports.account_row(db, account, start, end))


@router.patch("/accounts/{account_id}", response_model=AccountOut, summary="Editar ou arquivar")
async def update_account(
    account_id: uuid.UUID,
    data: AccountUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> AccountOut:
    account = await accounts.get_account(db, account_id)
    await accounts.update_account(
        db, account, name=data.name, notes=data.notes, archived=data.archived
    )
    await record_audit(
        db,
        action="marketing.account_updated",
        actor=user,
        entity_type="marketing_account",
        entity_id=account.id,
        changes=data.model_dump(exclude_none=True),
    )
    await db.commit()
    start, end = _period(None, None)
    return AccountOut(**await reports.account_row(db, account, start, end))


@router.post(
    "/accounts/{account_id}/report-link", response_model=ReportLinkOut, summary="Gerar link"
)
async def create_report_link(
    account_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> ReportLinkOut:
    """Cria (ou troca) o link só leitura. O link antigo deixa de funcionar."""
    account = await accounts.get_account(db, account_id)
    account.report_token = secrets.token_urlsafe(24)
    await record_audit(
        db,
        action="marketing.report_link",
        actor=user,
        entity_type="marketing_account",
        entity_id=account.id,
    )
    await db.commit()
    return ReportLinkOut(url=_report_url(account.report_token))


@router.get("/accounts/{account_id}/report-link", response_model=ReportLinkOut, summary="Ver link")
async def get_report_link(
    account_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> ReportLinkOut:
    account = await accounts.get_account(db, account_id)
    if not account.report_token:
        raise AppError(404, "no_report_link", "Esse cliente ainda não tem link de relatório.")
    return ReportLinkOut(url=_report_url(account.report_token))


@router.delete(
    "/accounts/{account_id}/report-link",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Desativar link",
)
async def revoke_report_link(
    account_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> Response:
    account = await accounts.get_account(db, account_id)
    account.report_token = None
    await record_audit(
        db,
        action="marketing.report_link_revoked",
        actor=user,
        entity_type="marketing_account",
        entity_id=account.id,
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/accounts/{account_id}/report.pdf", summary="Relatório em PDF")
async def report_pdf(
    account_id: uuid.UUID,
    date_from: date | None = None,
    date_to: date | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Response:
    account = await accounts.get_account(db, account_id)
    start, end = _period(date_from, date_to)
    document = reports.report_html(await reports.report_data(db, account, start, end))
    pdf = reports.report_pdf(document)
    filename = f"relatorio-anuncios-{start:%Y%m%d}-{end:%Y%m%d}.pdf"
    return Response(
        pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/accounts/{account_id}/leads",
    response_model=list[ClientLeadOut],
    summary="Leads do Lead Ads do cliente",
)
async def client_leads(
    account_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[ClientLeadOut]:
    account = await accounts.get_account(db, account_id)
    return [ClientLeadOut(**r) for r in await reports.client_leads(db, account)]


# --- Público: link só leitura do relatório ---------------------------------------------------


@router.get("/report/{token}", include_in_schema=False, response_class=HTMLResponse)
async def public_report(
    token: str,
    days: int = Query(30, ge=7, le=90),
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Página do cliente (sem login). Só mostra os números da Meta da conta dele."""
    account = (
        await db.scalar(select(MarketingAccount).where(MarketingAccount.report_token == token))
        if len(token) >= 20
        else None
    )
    if account is None or account.archived_at is not None:
        raise AppError(404, "not_found", "Relatório não encontrado.")
    end = today_local()
    data = await reports.report_data(db, account, end - timedelta(days=days - 1), end)
    return HTMLResponse(
        reports.report_html(data),
        headers={"Cache-Control": "private, max-age=300", "X-Robots-Tag": "noindex"},
    )
