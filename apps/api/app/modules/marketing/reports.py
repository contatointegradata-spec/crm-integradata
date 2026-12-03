"""Visão de agência (todos os clientes de tráfego) e relatório do cliente (HTML, PDF e link).

- `overview`: uma linha por conta de marketing com investimento, resultados, alertas e quanto
  o cliente paga de gestão (MRR dos contratos ativos da empresa).
- `report_html`: o mesmo HTML vira a página do link só leitura e o PDF (WeasyPrint).
"""

import html
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.money import q
from app.modules.contracts.models import Contract
from app.modules.contracts.service import LIVE
from app.modules.marketing import accounts
from app.modules.marketing.models import (
    MarketingAccount,
    MetaCampaign,
    MetaConnection,
    MetaInsightDaily,
    MetaLeadEvent,
)
from app.modules.marketing.service import campaign_ids, summary

STALE_SYNC = timedelta(hours=6)


def _ratio(a: Decimal, b: int) -> Decimal | None:
    return q(a / b) if b else None


async def _connection(db: AsyncSession, account_id: Any) -> MetaConnection | None:
    return await db.scalar(select(MetaConnection).where(MetaConnection.account_id == account_id))


async def _mrr(db: AsyncSession, company_id: Any) -> Decimal | None:
    if company_id is None:
        return None
    total = await db.scalar(
        select(func.coalesce(func.sum(Contract.monthly_value), 0)).where(
            Contract.company_id == company_id,
            Contract.deleted_at.is_(None),
            Contract.status.in_(LIVE),
        )
    )
    return q(Decimal(total or 0))


async def account_row(
    db: AsyncSession, account: MarketingAccount, date_from: date, date_to: date
) -> dict[str, Any]:
    conn = await _connection(db, account.id)
    ids = campaign_ids(conn)
    totals = (
        await db.execute(
            select(
                func.coalesce(func.sum(MetaInsightDaily.spend), 0),
                func.coalesce(func.sum(MetaInsightDaily.impressions), 0),
                func.coalesce(func.sum(MetaInsightDaily.link_clicks), 0),
                func.coalesce(func.sum(MetaInsightDaily.leads), 0),
                func.coalesce(func.sum(MetaInsightDaily.messages), 0),
            ).where(
                MetaInsightDaily.day >= date_from,
                MetaInsightDaily.day <= date_to,
                MetaInsightDaily.campaign_external_id.in_(ids),
            )
        )
    ).one()
    spend = q(Decimal(totals[0] or 0))
    leads, messages = int(totals[3] or 0), int(totals[4] or 0)
    active = int(
        await db.scalar(
            select(func.count())
            .select_from(MetaCampaign)
            .where(MetaCampaign.external_id.in_(ids), MetaCampaign.effective_status == "ACTIVE")
        )
        or 0
    )
    recent_spend = Decimal(
        await db.scalar(
            select(func.coalesce(func.sum(MetaInsightDaily.spend), 0)).where(
                MetaInsightDaily.day >= today_local() - timedelta(days=1),
                MetaInsightDaily.campaign_external_id.in_(ids),
            )
        )
        or 0
    )
    client_leads = int(
        await db.scalar(
            select(func.count())
            .select_from(MetaLeadEvent)
            .where(MetaLeadEvent.account_id == account.id, MetaLeadEvent.data.is_not(None))
        )
        or 0
    )

    alerts: list[dict[str, str]] = []
    if conn is None:
        alerts.append({"code": "not_connected", "message": "Meta não conectada"})
    elif not conn.ad_account_id:
        alerts.append({"code": "no_ad_account", "message": "Escolha a conta de anúncios"})
    else:
        if conn.status == "error":
            alerts.append({"code": "sync_error", "message": conn.last_error or "Erro na Meta"})
        if conn.last_sync_at is None or datetime.now(UTC) - conn.last_sync_at > STALE_SYNC:
            alerts.append({"code": "stale_sync", "message": "Sincronização atrasada"})
        if active and not recent_spend:
            alerts.append({"code": "no_delivery", "message": "Campanha ativa sem gasto há 2 dias"})

    return {
        "id": account.id,
        "name": account.name,
        "is_house": account.is_house,
        "company_id": account.company_id,
        "notes": account.notes,
        "archived": account.archived_at is not None,
        "report_link": bool(account.report_token),
        "connected": conn is not None,
        "ad_account_name": conn.ad_account_name if conn else None,
        "page_name": conn.page_name if conn else None,
        "ig_username": conn.ig_username if conn else None,
        "last_sync_at": conn.last_sync_at if conn else None,
        "spend": spend,
        "impressions": int(totals[1] or 0),
        "link_clicks": int(totals[2] or 0),
        "leads": leads,
        "messages": messages,
        "cost_per_lead": _ratio(spend, leads),
        "cost_per_message": _ratio(spend, messages),
        "active_campaigns": active,
        "client_leads": client_leads,
        "monthly_fee": await _mrr(db, account.company_id),
        "alerts": alerts,
    }


async def overview(
    db: AsyncSession, date_from: date, date_to: date, *, archived: bool = False
) -> list[dict[str, Any]]:
    return [
        await account_row(db, a, date_from, date_to)
        for a in await accounts.list_accounts(db, archived=archived)
    ]


# --- Relatório do cliente ------------------------------------------------------------------


def _brl(value: Any) -> str:
    if value is None:
        return "—"
    text = f"{Decimal(value):,.2f}"
    return "R$ " + text.replace(",", "X").replace(".", ",").replace("X", ".")


def _int(value: Any) -> str:
    return f"{int(value or 0):,}".replace(",", ".")


async def report_data(
    db: AsyncSession, account: MarketingAccount, date_from: date, date_to: date
) -> dict[str, Any]:
    with accounts.use_account(account.id):
        data = await summary(db, date_from, date_to)
    data["account"] = account.name
    return data


REPORT_CSS = """
@page { size: A4; margin: 16mm 14mm; }
* { box-sizing: border-box; }
body { font-family: Inter, 'Helvetica Neue', Arial, sans-serif; color: #101828; margin: 0;
  font-size: 12px; font-weight: 400; background: #fff; }
.wrap { max-width: 960px; margin: 0 auto; padding: 24px 16px; }
h1 { font-size: 22px; font-weight: 500; margin: 0; }
.muted { color: #667085; }
.kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 20px 0; }
.kpi { border: 1px solid #EDEEF1; border-radius: 8px; padding: 10px 12px; }
.kpi b { display: block; font-size: 17px; font-weight: 500; margin-top: 2px; }
table { width: 100%; border-collapse: collapse; margin-top: 8px; }
th, td { text-align: left; padding: 7px 6px; border-bottom: 1px solid #EDEEF1; }
th { font-weight: 500; color: #667085; font-size: 11px; }
td.n, th.n { text-align: right; font-variant-numeric: tabular-nums; }
h2 { font-size: 14px; font-weight: 500; margin: 24px 0 4px; }
.bars { display: flex; align-items: flex-end; gap: 2px; height: 90px; margin-top: 8px; }
.bars div { flex: 1; background: #3E63DD; border-radius: 2px 2px 0 0; min-height: 1px; }
footer { margin-top: 28px; font-size: 10px; color: #98A2B3; }
@media (max-width: 640px) { .kpis { grid-template-columns: repeat(2, 1fr); } }
"""


def report_html(data: dict[str, Any]) -> str:
    """HTML autocontido (sem recursos externos): serve para a página e para o PDF."""
    t = data["totals"]
    period = f"{data['date_from']:%d/%m/%Y} a {data['date_to']:%d/%m/%Y}"
    kpis = [
        ("Investimento", _brl(t["spend"])),
        ("Alcance", _int(t["reach"])),
        ("Impressões", _int(t["impressions"])),
        ("Cliques no link", _int(t["link_clicks"])),
        ("Leads", _int(t["leads"])),
        ("Custo por lead", _brl(t["cost_per_lead"])),
        ("Conversas iniciadas", _int(t["messages"])),
        ("Custo por conversa", _brl(_ratio(Decimal(t["spend"]), int(t["messages"])))),
    ]
    peak = max((Decimal(d["spend"]) for d in data["days"]), default=Decimal(0)) or Decimal(1)
    bars = "".join(
        f"<div title='{d['day']:%d/%m}: {_brl(d['spend'])}' "
        f"style='height:{int(Decimal(d['spend']) * 100 / peak)}%'></div>"
        for d in data["days"]
    )
    rows = (
        "".join(
            "<tr>"
            f"<td>{html.escape(c['name'])}</td>"
            f"<td class='n'>{_brl(c['spend'])}</td>"
            f"<td class='n'>{_int(c['impressions'])}</td>"
            f"<td class='n'>{_int(c['link_clicks'])}</td>"
            f"<td class='n'>{_int(c['leads'])}</td>"
            f"<td class='n'>{_int(c['messages'])}</td>"
            f"<td class='n'>{_brl(c['cost_per_lead'])}</td>"
            "</tr>"
            for c in data["campaigns"]
            if Decimal(c["spend"]) or c["leads"] or c["messages"]
        )
        or "<tr><td colspan='7' class='muted'>Nenhuma campanha com gasto no período.</td></tr>"
    )
    kpi_html = "".join(
        f"<div class='kpi'><span class='muted'>{k}</span><b>{v}</b></div>" for k, v in kpis
    )
    name = html.escape(data["account"])
    return (
        "<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<meta name='robots' content='noindex'>"
        f"<title>Relatório de anúncios — {name}</title><style>{REPORT_CSS}</style></head>"
        f"<body><div class='wrap'><h1>Relatório de anúncios — {name}</h1>"
        f"<p class='muted'>Facebook e Instagram · {period}</p>"
        f"<div class='kpis'>{kpi_html}</div>"
        f"<h2>Investimento por dia</h2><div class='bars'>{bars}</div>"
        "<h2>Campanhas</h2><table><thead><tr><th>Campanha</th><th class='n'>Investimento</th>"
        "<th class='n'>Impressões</th><th class='n'>Cliques</th><th class='n'>Leads</th>"
        "<th class='n'>Conversas</th><th class='n'>Custo/lead</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
        f"<footer>Gerado em {datetime.now(UTC):%d/%m/%Y} pela Integradata · números da Meta "
        "(podem mudar até 72 h depois, pela atribuição).</footer></div></body></html>"
    )


def report_pdf(document: str) -> bytes:
    from weasyprint import HTML  # import tardio: só carrega pango quando gera PDF

    from app.modules.contracts.render import _block_remote

    pdf: bytes = HTML(string=document, url_fetcher=_block_remote).write_pdf()
    return pdf


async def client_leads(
    db: AsyncSession, account: MarketingAccount, limit: int = 500
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(MetaLeadEvent)
            .where(MetaLeadEvent.account_id == account.id, MetaLeadEvent.data.is_not(None))
            .order_by(MetaLeadEvent.created_at.desc())
            .limit(limit)
        )
    ).scalars()
    return [
        {
            "id": r.leadgen_id,
            "created_at": r.created_at,
            "campaign_id": r.campaign_external_id,
            **{
                k: (r.data or {}).get(k)
                for k in ("name", "email", "phone", "city", "message", "utm_campaign", "utm_source")
            },
        }
        for r in rows
    ]
