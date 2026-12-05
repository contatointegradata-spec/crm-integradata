"""Ponto de entrada da API (FastAPI).

Rodar localmente:  uvicorn app.main:app --reload
"""

import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.routing import Route

from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import request_id_var, setup_logging
from app.core.rate_limit import SlidingWindowLimiter
from app.modules.activities.router import router as activities_router
from app.modules.api_keys.router import router as api_keys_router
from app.modules.assistant.router import router as assistant_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.automations.router import router as automations_router
from app.modules.capture.router import router as capture_router
from app.modules.catalog.router import router as catalog_router
from app.modules.companies.router import router as companies_router
from app.modules.contacts.router import router as contacts_router
from app.modules.contracts.router import router as contracts_router
from app.modules.conversations.router import router as conversations_router
from app.modules.custom_fields.router import router as custom_fields_router
from app.modules.dashboard.reports import router as reports_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.dedupe.router import router as dedupe_router
from app.modules.forms.router import router as forms_router
from app.modules.google.router import router as google_router
from app.modules.health.router import router as health_router
from app.modules.imports.router import router as imports_router
from app.modules.marketing.router import media_router
from app.modules.marketing.router import router as marketing_router
from app.modules.marketing.studio_router import router as studio_router
from app.modules.opportunities.router import router as opportunities_router
from app.modules.pipelines.router import router as pipelines_router
from app.modules.prospecting.router import router as prospecting_router
from app.modules.sales.router import router as sales_router
from app.modules.search.router import router as search_router
from app.modules.tags.router import router as tags_router
from app.modules.tasks.router import router as tasks_router
from app.modules.today.router import router as today_router
from app.modules.users.router import router as users_router
from app.modules.webhooks.router import router as webhooks_router

logger = logging.getLogger("app.access")

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def _init_sentry(dsn: str, env: str) -> None:
    try:
        import sentry_sdk
    except ImportError:  # extra opcional: pip install .[sentry]
        logger.warning("SENTRY_DSN definido, mas sentry-sdk não está instalado")
        return
    sentry_sdk.init(dsn=dsn, environment=env, traces_sample_rate=0.1, send_default_pii=False)


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)
    if settings.sentry_dsn:
        _init_sentry(settings.sentry_dsn, settings.app_env)

    # Servidor MCP (Fase 4): um por app; o gerenciador de sessões roda junto com a API.
    from app.mcp.server import build as build_mcp

    mcp_server, _, mcp_app = build_mcp()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(
        lifespan=lifespan,
        title=settings.app_name,
        version="0.4.0",
        description="API interna do CRM Integradata.",
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
    )
    app.state.login_limiter = SlidingWindowLimiter(
        settings.login_max_attempts, settings.login_window_seconds
    )

    register_error_handlers(app)

    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Reaproveita o X-Request-ID do proxy (se vier) para correlacionar logs.
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex
        token = request_id_var.set(rid)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_var.reset(token)
        response.headers["X-Request-ID"] = rid
        embeddable = "frame-ancestors" in response.headers.get("content-security-policy", "")
        for key, value in SECURITY_HEADERS.items():
            if key == "X-Frame-Options" and embeddable:
                continue  # formulários públicos podem ser exibidos em iframe noutros sites
            response.headers.setdefault(key, value)
        if request.url.path not in ("/healthz", "/readyz"):
            logger.info(
                "request",
                extra={
                    "request_id": rid,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )
        return response

    app.include_router(health_router)

    api_v1 = APIRouter(prefix="/api/v1")
    api_v1.include_router(auth_router)
    # dedupe antes de contacts/companies: "/contacts/merge" não pode cair em "/contacts/{id}".
    for router in (
        dedupe_router,
        contacts_router,
        companies_router,
        activities_router,
        tasks_router,
        tags_router,
        custom_fields_router,
        imports_router,
        search_router,
        today_router,
        users_router,
        pipelines_router,
        opportunities_router,
        contracts_router,
        dashboard_router,
        reports_router,
        capture_router,
        api_keys_router,
        webhooks_router,
        audit_router,
        forms_router,
        automations_router,
        studio_router,  # antes do marketing_router: /marketing/studio/* é mais específico
        marketing_router,
        media_router,
        catalog_router,
        conversations_router,
        google_router,
        assistant_router,
        sales_router,
        prospecting_router,
    ):
        api_v1.include_router(router)
    app.include_router(api_v1)
    app.state.mcp_server = mcp_server

    class McpNoSlash:
        """Clientes MCP usam "/mcp" (sem barra): encaminha como "/mcp/" em vez de redirecionar.
        É uma classe (não função) para o Starlette tratá-la como app ASGI."""

        async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
            await mcp_app({**scope, "root_path": "/mcp", "path": "/mcp/"}, receive, send)

    app.router.routes.append(
        Route("/mcp", endpoint=McpNoSlash(), methods=["GET", "POST", "DELETE"])
    )
    app.mount("/mcp", mcp_app)

    return app


app = create_app()
