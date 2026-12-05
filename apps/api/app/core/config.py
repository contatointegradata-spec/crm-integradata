"""Configuração central, lida de variáveis de ambiente (e do `.env`, se existir).

Use sempre `get_settings()` — o resultado é cacheado, então a leitura acontece
uma única vez por processo.
"""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Valor padrão só para desenvolvimento. Em produção a API se recusa a subir com ele.
DEV_SECRET_KEY = "dev-secret-key-nao-use-em-producao-0000000000"  # noqa: S105


class Settings(BaseSettings):
    # Procura o .env na pasta atual e na raiz do monorepo (rodando de apps/api).
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_name: str = "CRM Integradata"
    log_level: str = "INFO"
    secret_key: str = DEV_SECRET_KEY
    public_url: str = "http://localhost:8080"

    database_url: str = "postgresql+asyncpg://crm:crm-dev-password@localhost:5432/crm"
    # String vazia desativa o Redis (usado nos testes).
    redis_url: str = "redis://localhost:6379/0"

    session_ttl_hours: int = 168
    session_cookie_name: str = "crm_session"
    # None = automático: True em produção, False no resto.
    cookie_secure: bool | None = None
    # Lista separada por vírgula (pydantic-settings exigiria JSON para list[str]).
    cors_origins: str = ""

    login_max_attempts: int = 10
    login_window_seconds: int = 900

    sentry_dsn: str = ""

    # Captura de leads: máximo de envios por minuto, por fonte e IP (webhook público).
    capture_rate_limit: int = 60
    # Webhooks de saída: tempo máximo de cada envio e se URLs de rede interna são aceitas
    # (bloqueadas por padrão contra SSRF; só ligue se o destino estiver na mesma rede).
    webhook_timeout_seconds: int = 10
    webhook_allow_private_urls: bool = False

    # Chave Fernet para criptografar tokens de terceiros (Meta). Vazia: derivada da SECRET_KEY.
    encryption_key: str = ""

    # Meta (Marketing API, Páginas, Instagram). A versão fica fixa e é trocada de propósito.
    meta_graph_version: str = "v27.0"
    meta_graph_url: str = "https://graph.facebook.com"
    # Quantos dias de métricas a sincronização recalcula (a Meta ajusta os números por dias).
    meta_insights_days: int = 7

    # Busca de leads por IA (Fase 4). Sem as chaves a tela avisa e não chama nada.
    anthropic_api_key: str = ""
    leads_model: str = "claude-opus-5-5"
    # Assistente de IA no CRM (usa a mesma ANTHROPIC_API_KEY).
    assistant_model: str = "claude-opus-5-5"
    google_places_api_key: str = ""
    # Orçamento mensal da busca (Google Places + Claude), em dólares. 0 = sem limite.
    leads_monthly_budget_usd: float = 20.0
    # Custo estimado por chamada de Text Search com os campos usados (confira na tabela do Google).
    leads_places_cost_usd: float = 0.035

    # Busca de leads pela base pública de CNPJ da Receita (gratuita, sem chave; ADR-063).
    # O worker baixa o espelho em Parquet do Hugging Face uma vez por mês e monta uma cópia
    # local enxuta (~1,5 GB) nesta pasta; no Docker é o volume "cnpj" (API e worker).
    cnpj_data_dir: str = "./data/cnpj"
    cnpj_dataset: str = "cnpjaberto/cnpj-dados-receita-brasil-{competencia}"
    cnpj_hub_url: str = "https://huggingface.co"
    # Limites do DuckDB na montagem/consulta (a montagem usa disco temporário além disso).
    cnpj_memory_limit: str = "1GB"
    cnpj_threads: int = 2
    # Depois do primeiro download (feito pelo botão), o worker confere todo dia se saiu
    # competência nova e atualiza sozinho.
    cnpj_auto_update: bool = True

    # Google Agenda (OAuth2). Redirect URI autorizada no Google Cloud:
    #   {PUBLIC_URL}/api/v1/google/oauth/callback
    google_oauth_client_id: str = ""
    google_oauth_client_secret: str = ""
    # Reuniões: duração padrão e janela em que o agente pode oferecer horários (Brasília).
    meeting_duration_min: int = 30
    meeting_start_hour: int = 9
    meeting_end_hour: int = 18
    # Antecedência mínima para marcar (horas).
    meeting_min_notice_hours: int = 2

    # Follow-up pelo WhatsApp: no máximo N envios por dia (protege o número contra bloqueio).
    followup_daily_limit: int = 40

    # Pasta das imagens enviadas pelo CRM (publicações e anúncios). No Docker: volume "media".
    media_dir: str = "./data/media"
    media_max_mb: int = 8
    media_video_max_mb: int = 100

    # Fuso usado para "hoje", "atrasado" etc. (o servidor roda em UTC).
    app_timezone: str = "America/Sao_Paulo"

    # Dados da CONTRATADA (a própria Integradata) usados nos contratos: {{contratada.*}}
    company_name: str = "Integradata"
    company_legal_name: str = "Integradata"
    company_cnpj: str = ""
    company_address: str = ""
    company_city: str = "Patos de Minas"
    company_state: str = "MG"
    company_email: str = ""
    company_phone: str = ""

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def secure_cookies(self) -> bool:
        return self.is_production if self.cookie_secure is None else self.cookie_secure

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @model_validator(mode="before")
    @classmethod
    def _empty_strings_to_none(cls, data: object) -> object:
        # `COOKIE_SECURE=` vazio no .env deve significar "automático", não erro.
        if isinstance(data, dict) and data.get("cookie_secure") == "":
            data["cookie_secure"] = None
        return data

    @model_validator(mode="after")
    def _check_production(self) -> "Settings":
        weak = (
            self.secret_key == DEV_SECRET_KEY
            or self.secret_key.startswith("troque")  # valor de exemplo do .env.example
            or len(self.secret_key) < 32
        )
        if self.is_production and weak:
            raise ValueError("SECRET_KEY inválida para produção (mín. 32 caracteres).")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
