"""Worker de jobs em background (ARQ + Redis).

Rodar:  arq app.jobs.worker.WorkerSettings

Jobs:
- `ping`: prova que a fila funciona.
- `contract_alerts` (todo dia às 07:05, horário de Brasília): tarefas de vencimento e
  reajuste (30/15/7 dias), "em renovação", renovação automática e encerramento.

- `deliver_webhooks` (a cada minuto e logo após cada evento): roda as automações pendentes
  e envia os webhooks de saída pendentes, com retentativas e espera crescente.
- `automation_schedule` (todo dia às 07:15): gatilhos de agenda das automações
  (tarefa atrasada, contrato a vencer).
- `sync_meta` (toda hora): campanhas e métricas da Meta, se conectada.
- `publish_posts` (todo minuto): publicações agendadas no Facebook/Instagram.
- `send_capi` (todo minuto): eventos da Conversions API (Lead, Lead qualificado, Compra).

- `followups_due` (todo minuto): follow-ups vencidos viram o evento `followup.due` (n8n envia).
- `followups_remarketing` (todo dia às 08:40): inicia as cadências de remarketing.
- `sync_cnpj` (pelo botão em Buscar leads) e `sync_cnpj_auto` (todo dia às 03:20, só se a base
  já foi baixada uma vez): baixa a base pública de CNPJ da Receita quando sai competência nova.
"""

import logging
from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings
from arq.worker import func

import app.models  # noqa: F401  (registra todas as tabelas: as FKs entre módulos precisam)
from app.core.config import get_settings
from app.core.db import get_sessionmaker
from app.core.logging import setup_logging

logger = logging.getLogger("app.worker")


async def ping(ctx: dict[str, Any]) -> str:
    logger.info("job ping executado")
    return "pong"


async def contract_alerts(ctx: dict[str, Any]) -> dict[str, int]:
    from app.modules.contracts.service import run_alerts

    async with get_sessionmaker()() as db:
        result = await run_alerts(db)
        await db.commit()
    logger.info("alertas de contratos", extra=result)
    return result


async def deliver_webhooks(ctx: dict[str, Any]) -> dict[str, int]:
    """Roda as automações pendentes e depois envia os webhooks de saída pendentes.

    As automações vêm primeiro porque uma ação pode gerar eventos (e webhooks) novos.
    """
    from app.modules.automations.service import run_pending
    from app.modules.webhooks.service import deliver_pending

    async with get_sessionmaker()() as db:
        runs = await run_pending(db)
        await db.commit()
    if any(runs.values()):
        logger.info("automações", extra=runs)
    async with get_sessionmaker()() as db:
        result = await deliver_pending(db)
        await db.commit()
    if any(result.values()):
        logger.info("webhooks de saída", extra=result)
    return {**{f"automation_{k}": v for k, v in runs.items()}, **result}


async def automation_schedule(ctx: dict[str, Any]) -> dict[str, int]:
    """Todo dia: tarefas atrasadas e contratos a vencer disparam as automações."""
    from app.modules.automations.service import scan_scheduled

    async with get_sessionmaker()() as db:
        result = await scan_scheduled(db)
        await db.commit()
    logger.info("gatilhos de agenda", extra=result)
    return result


async def sync_meta(ctx: dict[str, Any]) -> dict[str, int]:
    """A cada hora: copia campanhas e métricas da Meta de cada conta (Integradata e clientes)."""
    from sqlalchemy import select

    from app.core.errors import AppError
    from app.modules.marketing.accounts import use_account
    from app.modules.marketing.models import MarketingAccount, MetaConnection
    from app.modules.marketing.service import sync

    total: dict[str, int] = {}
    async with get_sessionmaker()() as db:
        rows = (
            await db.execute(
                select(MetaConnection.account_id)
                .join(MarketingAccount, MarketingAccount.id == MetaConnection.account_id)
                .where(
                    MetaConnection.ad_account_id.is_not(None),
                    MarketingAccount.archived_at.is_(None),
                )
            )
        ).scalars()
        for account_id in list(rows):
            with use_account(account_id):
                try:
                    result = await sync(db)
                except AppError as exc:
                    logger.warning(
                        "sincronização da Meta falhou",
                        extra={"error": exc.message, "account": str(account_id)},
                    )
                    result = {}
            await db.commit()
            for key, value in result.items():
                total[key] = total.get(key, 0) + value
    if total:
        logger.info("Meta sincronizada", extra=total)
    return total


async def send_capi(ctx: dict[str, Any]) -> dict[str, int]:
    """A cada minuto: envia à Meta os eventos de conversão do CRM que estão na fila."""
    from app.modules.marketing.capi import send_pending

    async with get_sessionmaker()() as db:
        result = await send_pending(db)
        await db.commit()
    if result:
        logger.info("Conversions API", extra=result)
    return result


async def publish_posts(ctx: dict[str, Any]) -> dict[str, int]:
    """A cada minuto: publica no Facebook/Instagram o que foi agendado para agora."""
    from app.modules.marketing.posts import publish_due

    async with get_sessionmaker()() as db:
        result = await publish_due(db)
        await db.commit()
    if any(result.values()):
        logger.info("publicações agendadas", extra=result)
    return result


async def followups_due(ctx: dict[str, Any]) -> dict[str, int]:
    """A cada minuto: avisa o n8n (evento `followup.due`) dos follow-ups que venceram."""
    from app.modules.followups.service import dispatch_due

    async with get_sessionmaker()() as db:
        result = await dispatch_due(db)
        await db.commit()
    if any(result.values()):
        logger.info("follow-ups", extra=result)
    return result


async def followups_remarketing(ctx: dict[str, Any]) -> dict[str, int]:
    """Todo dia: coloca nas cadências de remarketing quem foi perdido/sumiu há N dias."""
    from app.modules.followups.service import scan_remarketing

    async with get_sessionmaker()() as db:
        result = await scan_remarketing(db)
        await db.commit()
    logger.info("remarketing", extra=result)
    return result


CNPJ_TIMEOUT_S = 5 * 3600  # download (~4,5 GB) + montagem; o padrão do ARQ é 5 minutos


async def sync_cnpj(ctx: dict[str, Any], force: bool = False) -> dict[str, Any]:
    """Baixa a competência mais recente da base de CNPJ e monta a cópia local (ADR-063)."""
    from app.modules.leads import cnpj_base

    result = await cnpj_base.sync(force=force)
    logger.info("base de CNPJ", extra=result)
    return result


async def sync_cnpj_auto(ctx: dict[str, Any]) -> dict[str, Any] | None:
    """Todo dia: atualiza sozinho quando sai competência nova. Nunca faz o PRIMEIRO download
    (são ~4,5 GB; quem decide é o botão em Buscar leads)."""
    from app.modules.leads import cnpj_base

    if not get_settings().cnpj_auto_update or cnpj_base.current() is None:
        return None
    if cnpj_base.read_state().get("status") == "running":
        return None
    try:
        return await cnpj_base.sync()
    except Exception:  # o erro já fica no estado (aparece na tela); tenta de novo amanhã
        return None


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(get_settings().log_level)
    from app.modules.leads import cnpj_base

    cnpj_base.mark_interrupted()  # uma sincronização "rodando" morreu com o worker anterior
    logger.info("worker iniciado")


class WorkerSettings:
    functions: ClassVar[list[Any]] = [
        ping,
        contract_alerts,
        deliver_webhooks,
        automation_schedule,
        sync_meta,
        publish_posts,
        send_capi,
        followups_due,
        followups_remarketing,
        func(sync_cnpj, timeout=CNPJ_TIMEOUT_S),
    ]
    # cron do ARQ é em UTC: 10:05 UTC = 07:05 em Brasília.
    cron_jobs: ClassVar[list[Any]] = [
        cron(contract_alerts, hour=10, minute=5, run_at_startup=True),
        cron(deliver_webhooks, second=0),  # todo minuto
        cron(automation_schedule, hour=10, minute=15),  # 07:15 em Brasília
        cron(publish_posts, second=30),  # todo minuto (no segundo 30)
        cron(send_capi, second=45),  # todo minuto (no segundo 45)
        cron(sync_meta, minute=23),  # toda hora (minuto "quebrado" para não coincidir com outros)
        cron(followups_due, second=15),  # todo minuto (o deliver_webhooks entrega no seguinte)
        cron(followups_remarketing, hour=11, minute=40),  # 08:40 em Brasília
        cron(sync_cnpj_auto, hour=6, minute=20, timeout=CNPJ_TIMEOUT_S),  # 03:20 em Brasília
    ]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url or "redis://localhost:6379/0")
