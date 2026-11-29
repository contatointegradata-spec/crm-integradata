"""Worker de jobs em background (ARQ + Redis).

Rodar:  arq app.jobs.worker.WorkerSettings

Na Fase 0 só existe o job `ping`, para provar que a fila funciona. Nas próximas
fases entram: processamento de capturas, envio de webhooks com retentativa,
alertas de contratos e busca de leads.
"""

import logging
from typing import Any, ClassVar

from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.logging import setup_logging

logger = logging.getLogger("app.worker")


async def ping(ctx: dict[str, Any]) -> str:
    logger.info("job ping executado")
    return "pong"


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(get_settings().log_level)
    logger.info("worker iniciado")


class WorkerSettings:
    functions: ClassVar[list[Any]] = [ping]
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url or "redis://localhost:6379/0")
