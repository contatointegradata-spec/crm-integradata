"""Worker de jobs em background (ARQ + Redis).

Rodar:  arq app.jobs.worker.WorkerSettings

Jobs:
- `ping`: prova que a fila funciona.
- `contract_alerts` (todo dia às 07:05, horário de Brasília): tarefas de vencimento e
  reajuste (30/15/7 dias), "em renovação", renovação automática e encerramento.

Próximas fases: processamento de capturas, webhooks de saída e busca de leads.
"""

import logging
from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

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


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(get_settings().log_level)
    logger.info("worker iniciado")


class WorkerSettings:
    functions: ClassVar[list[Any]] = [ping, contract_alerts]
    # cron do ARQ é em UTC: 10:05 UTC = 07:05 em Brasília.
    cron_jobs: ClassVar[list[Any]] = [cron(contract_alerts, hour=10, minute=5, run_at_startup=True)]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url or "redis://localhost:6379/0")
