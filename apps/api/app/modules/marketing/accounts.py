"""Contas de marketing: a da Integradata ("casa") e as dos clientes de tráfego.

Como funciona o "cliente selecionado":
- O front manda o header `X-Marketing-Account` (id da conta) em toda chamada de /marketing.
- A dependência do router guarda a conta num ContextVar. Daí em diante `get_connection()`
  e as consultas do módulo já trabalham na conta certa, sem passar o id de mão em mão.
- Sem header (ou "house"), vale a conta da casa: tudo que existia antes continua igual.
- Worker e webhook escolhem a conta com `use_account(...)`.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.marketing.models import MarketingAccount

HOUSE_NAME = "Integradata"

_current: ContextVar[uuid.UUID | None] = ContextVar("marketing_account", default=None)


def set_current(account_id: uuid.UUID | None) -> None:
    _current.set(account_id)


@contextmanager
def use_account(account_id: uuid.UUID | None) -> Iterator[None]:
    """Executa um trecho (job, webhook) na conta indicada."""
    token = _current.set(account_id)
    try:
        yield
    finally:
        _current.reset(token)


async def house_account(db: AsyncSession) -> MarketingAccount:
    """A conta da Integradata. Criada na migração; recriada aqui se faltar (testes, banco novo)."""
    account = await db.scalar(
        select(MarketingAccount)
        .where(MarketingAccount.is_house.is_(True))
        .order_by(MarketingAccount.created_at)
        .limit(1)
    )
    if account is None:
        account = MarketingAccount(name=HOUSE_NAME, is_house=True)
        db.add(account)
        await db.flush()
    return account


async def current_account(db: AsyncSession) -> MarketingAccount:
    account_id = _current.get()
    if account_id is not None:
        account = await db.get(MarketingAccount, account_id)
        if account is not None:
            return account
    return await house_account(db)


async def current_account_id(db: AsyncSession) -> uuid.UUID:
    return (await current_account(db)).id


async def resolve(db: AsyncSession, raw: str | None) -> MarketingAccount:
    """Conta pedida no header (id) ou a da casa ("house" ou vazio)."""
    if not raw or raw == "house":
        return await house_account(db)
    try:
        account_id = uuid.UUID(raw)
    except ValueError as exc:
        raise AppError(400, "invalid_account", "Conta de marketing inválida.") from exc
    account = await db.get(MarketingAccount, account_id)
    if account is None:
        raise AppError(404, "account_not_found", "Conta de marketing não encontrada.")
    return account


async def require_house(db: AsyncSession, message: str) -> MarketingAccount:
    """Recursos ligados ao funil do CRM (CAPI, lista de contatos) só existem na casa."""
    account = await current_account(db)
    if not account.is_house:
        raise AppError(409, "house_only", message)
    return account


async def get_account(db: AsyncSession, account_id: uuid.UUID) -> MarketingAccount:
    account = await db.get(MarketingAccount, account_id)
    if account is None:
        raise AppError(404, "account_not_found", "Conta de marketing não encontrada.")
    return account


async def list_accounts(db: AsyncSession, *, archived: bool = False) -> list[MarketingAccount]:
    await house_account(db)
    stmt = select(MarketingAccount).order_by(
        MarketingAccount.is_house.desc(), MarketingAccount.name
    )
    if not archived:
        stmt = stmt.where(MarketingAccount.archived_at.is_(None))
    return list((await db.execute(stmt)).scalars())


async def create_account(
    db: AsyncSession, *, name: str | None, company_id: uuid.UUID | None
) -> MarketingAccount:
    from app.modules.companies.models import Company

    company = None
    if company_id is not None:
        company = await db.get(Company, company_id)
        if company is None or company.deleted_at is not None:
            raise AppError(404, "company_not_found", "Empresa não encontrada.")
        existing = await db.scalar(
            select(MarketingAccount).where(MarketingAccount.company_id == company_id)
        )
        if existing is not None:
            if existing.archived_at is not None:  # reativar a que já existia
                existing.archived_at = None
                await db.flush()
                return existing
            raise AppError(409, "account_exists", "Essa empresa já tem conta de marketing.")
    final_name = (name or "").strip() or (company.name if company else "")
    if not final_name:
        raise AppError(422, "name_required", "Informe o nome do cliente ou escolha a empresa.")
    account = MarketingAccount(name=final_name[:200], company_id=company_id)
    db.add(account)
    await db.flush()
    return account


async def update_account(
    db: AsyncSession,
    account: MarketingAccount,
    *,
    name: str | None = None,
    notes: str | None = None,
    archived: bool | None = None,
) -> MarketingAccount:
    if name is not None and name.strip():
        account.name = name.strip()[:200]
    if notes is not None:
        account.notes = notes.strip() or None
    if archived is not None:
        if account.is_house and archived:
            raise AppError(409, "house_account", "A conta da Integradata não pode ser arquivada.")
        account.archived_at = datetime.now(UTC) if archived else None
    await db.flush()
    return account
