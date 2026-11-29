"""Health checks.

- `/healthz`: o processo está vivo (não toca em dependências). Usado pelo Docker.
- `/readyz`: pronto para receber tráfego (banco e Redis respondendo).
"""

import asyncio
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db

router = APIRouter(tags=["health"])
logger = logging.getLogger("app.health")


@router.get("/healthz", summary="Liveness")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


async def _check_redis(url: str) -> bool:
    from redis.asyncio import Redis  # import tardio: só quando há Redis configurado

    client = Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2)
    try:
        return bool(await client.ping())
    finally:
        await client.aclose()


@router.get("/readyz", summary="Readiness")
async def readyz(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    checks: dict[str, str] = {}

    try:
        await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=3)
        checks["database"] = "ok"
    except Exception as exc:
        logger.warning("readyz: banco indisponível", extra={"error": str(exc)})
        checks["database"] = "error"

    redis_url = get_settings().redis_url
    if redis_url:
        try:
            checks["redis"] = "ok" if await _check_redis(redis_url) else "error"
        except Exception as exc:
            logger.warning("readyz: redis indisponível", extra={"error": str(exc)})
            checks["redis"] = "error"

    ok = all(v == "ok" for v in checks.values())
    return JSONResponse(
        {"status": "ok" if ok else "degraded", "checks": checks}, status_code=200 if ok else 503
    )
