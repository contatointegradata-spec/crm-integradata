# CRM Integradata — atalhos do dia a dia. Rode `make help` para ver tudo.

COMPOSE      := docker compose
COMPOSE_DEV  := docker compose -f docker-compose.yml -f infra/docker-compose.dev.yml
API_DIR      := apps/api
WEB_DIR      := apps/web
VENV         := .venv/bin

.DEFAULT_GOAL := help
.PHONY: help env setup dev up down logs ps migrate makemigration seed create-admin \
        test test-api test-web lint lint-api lint-web format e2e backup

help: ## Mostra esta ajuda
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

env: ## Cria o .env a partir do .env.example (se ainda não existir)
	@test -f .env || (cp .env.example .env && echo ".env criado — revise os valores.")

# --- Docker ------------------------------------------------------------------
dev: env ## Sobe tudo com hot reload (http://localhost:8080)
	$(COMPOSE_DEV) up --build

up: env ## Sobe a stack em segundo plano (modo produção)
	$(COMPOSE) up -d --build

down: ## Derruba os containers (mantém os dados)
	$(COMPOSE) down

logs: ## Acompanha os logs
	$(COMPOSE) logs -f --tail=100

ps: ## Lista os containers
	$(COMPOSE) ps

migrate: ## Aplica as migrações do banco
	$(COMPOSE) exec api alembic upgrade head

makemigration: ## Gera migração a partir dos modelos: make makemigration m="descricao"
	$(COMPOSE) exec api alembic revision --autogenerate -m "$(m)"

seed: ## Popula o banco com dados de desenvolvimento
	$(COMPOSE) exec api python -m app.cli seed

create-admin: ## Cria um admin: make create-admin email=voce@x.com name="Seu Nome"
	@test -n "$(email)" -a -n "$(name)" || (echo 'Uso: make create-admin email=voce@x.com name="Seu Nome"' && exit 1)
	$(COMPOSE) exec api python -m app.cli create-admin --email "$(email)" --name "$(name)"

backup: ## Backup do Postgres em infra/backups (com rotação)
	./infra/backup.sh

# --- Local (sem Docker) ---------------------------------------------------------
setup: env ## Instala dependências locais (venv Python + npm)
	cd $(API_DIR) && python3.12 -m venv .venv && $(VENV)/pip install -U pip && $(VENV)/pip install -e ".[dev]"
	cd $(WEB_DIR) && npm ci

test: test-api test-web ## Roda todos os testes

test-api: ## Testes do back (pytest)
	cd $(API_DIR) && $(VENV)/pytest

test-web: ## Testes do front (vitest)
	cd $(WEB_DIR) && npm test

lint: lint-api lint-web ## Lint + tipos + formatação (igual ao CI)

lint-api:
	cd $(API_DIR) && $(VENV)/ruff check . && $(VENV)/ruff format --check . && $(VENV)/mypy app

lint-web:
	cd $(WEB_DIR) && npm run lint && npm run format:check

format: ## Formata o código (ruff + prettier)
	cd $(API_DIR) && $(VENV)/ruff check --fix . && $(VENV)/ruff format .
	cd $(WEB_DIR) && npm run format

e2e: ## Teste E2E (Playwright) contra a stack rodando
	cd $(WEB_DIR) && npm run e2e
