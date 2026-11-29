# CRM Integradata

CRM interno e exclusivo da **Integradata** (Patos de Minas - MG): contatos, empresas, pipeline,
contratos, captura de leads via n8n, busca de leads com IA e integração MCP com o Claude.

> **Status:** Fase 0 (fundação) concluída. Ver [roadmap](#roadmap).
> Uso restrito, todos os direitos reservados ([LICENSE](LICENSE)).

| Camada | Tecnologia |
|---|---|
| Front-end | Vue 3 + Vite, Vue Router, Pinia, TanStack Query, Tailwind CSS, lucide |
| Back-end | Python 3.12, FastAPI, SQLAlchemy 2 (async), Alembic, Pydantic v2 |
| Dados | PostgreSQL 16 (pg_trgm, pgvector), Redis + ARQ (jobs) |
| Infra | Docker Compose, Caddy (HTTPS automático), GitHub Actions |

```
├─ apps/
│  ├─ web/          # Vue 3 (src/{app,components,composables,features,pages,stores,lib,styles})
│  └─ api/          # FastAPI (app/{core,modules,integrations,mcp,jobs})
├─ infra/           # Caddyfile, override de dev, backup.sh
├─ docs/            # decisions.md (ADRs), api.md, mcp.md, integrations.md, briefing.md
├─ docker-compose.yml
├─ Makefile
└─ .env.example
```

---

## Pré-requisitos

- **Docker** com Docker Compose v2 (Docker Desktop no Mac/Windows, ou Docker Engine na VPS)
- `make` (já vem no macOS/Linux)
- Opcional, para rodar sem Docker e para os testes: **Python 3.12** e **Node 22+**

## Rodando localmente (Docker)

```bash
cp .env.example .env          # ou: make env — revise as senhas
make dev                      # sobe tudo com hot reload
# em outro terminal:
make seed                     # cria o admin de desenvolvimento
```

Acesse **http://localhost:8080** e entre com `admin@integradata.local` / `admin-dev-12345`
(definidos em `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD`).

| URL | O quê |
|---|---|
| http://localhost:8080 | CRM |
| http://localhost:8080/docs | Documentação da API (Swagger) |
| http://localhost:8080/healthz · `/readyz` | Health checks |

Para rodar como em produção (imagens otimizadas, em segundo plano): `make up` (ou `docker compose up -d --build`).

### Criar o primeiro admin "de verdade"

```bash
make create-admin email=voce@integradata.com.br name="Seu Nome"
# a senha é pedida no terminal (mín. 10 caracteres)
```

## Rodando sem Docker (desenvolvimento leve)

Útil para os testes e para mexer no código com o editor. Precisa de um Postgres e um Redis
acessíveis (dá para subir só eles: `docker compose up -d postgres redis`).

```bash
make setup                                     # venv Python + npm ci
cd apps/api && .venv/bin/alembic upgrade head  # migrações
.venv/bin/python -m app.cli seed               # admin de dev
.venv/bin/uvicorn app.main:app --reload        # API em :8000
cd ../web && npm run dev                       # front em :5173 (proxy /api → :8000)
```

## Comandos (`make help`)

| Comando | O que faz |
|---|---|
| `make dev` | Sobe tudo com hot reload |
| `make up` / `make down` | Sobe (produção) / derruba a stack |
| `make logs` | Logs de todos os serviços |
| `make migrate` | Aplica as migrações |
| `make makemigration m="..."` | Gera uma migração a partir dos modelos |
| `make seed` | Dados de desenvolvimento |
| `make create-admin email=... name=...` | Cria um administrador |
| `make test` | Testes do back (pytest) e do front (vitest) |
| `make lint` | Ruff, mypy, ESLint e Prettier (igual ao CI) |
| `make format` | Formata o código |
| `make e2e` | Teste E2E (Playwright) contra a stack rodando |
| `make backup` | Backup do Postgres com rotação em `infra/backups/` |

## Variáveis de ambiente

Todas estão documentadas em [`.env.example`](.env.example). As principais:

| Variável | Para quê |
|---|---|
| `APP_ENV` | `development` / `production` |
| `SECRET_KEY` | Chave secreta. **Obrigatório trocar em produção** (a API não sobe com o valor de exemplo) |
| `POSTGRES_*`, `DATABASE_URL` | Banco de dados |
| `REDIS_URL` | Redis (fila de jobs) |
| `SITE_ADDRESS` | `:80` local; o domínio em produção (HTTPS automático) |
| `HTTP_PORT` / `HTTPS_PORT` | Portas publicadas (local 8080/8443; VPS 80/443) |
| `SESSION_TTL_HOURS`, `LOGIN_MAX_ATTEMPTS` | Sessão e proteção do login |
| `SENTRY_DSN` | Monitoramento de erros (opcional) |

## Testes e qualidade

```bash
make lint   # ruff + mypy + eslint + prettier
make test   # pytest (SQLite em memória) + vitest
PW_CHANNEL=chrome make e2e   # E2E usando o Google Chrome instalado
```

O CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) roda em todo push e PR: lint, tipos,
testes do back em SQLite **e** em Postgres, validação das migrações (sobe/desce), testes e
build do front, validação do compose e build das imagens Docker.

## Interface

- **Ctrl/⌘ + K**: paleta de comandos · **/**: buscar · **?**: atalhos · **N**: novo · **[**: recolher menu
- **G** depois **H/C/E/P/O/T/A/L/R/S**: Hoje, Contatos, Empresas, Pipeline, Contratos, Tarefas,
  Captura, Buscar leads, Relatórios, Configurações
- Tema: tokens em [`apps/web/src/styles/tokens.css`](apps/web/src/styles/tokens.css). Para trocar
  a cor da marca, edite `--color-brand*`.

## MCP (Claude)

Em andamento (Fase 4). Plano e instruções de conexão em [docs/mcp.md](docs/mcp.md).

## Deploy

O guia completo (`docs/deploy.md`) vem na Fase 5. Resumo do caminho na VPS:

```bash
git clone <repo> && cd crm-integradata
cp .env.example .env    # APP_ENV=production, SECRET_KEY forte, senhas, SITE_ADDRESS=seu.dominio
                        # HTTP_PORT=80, HTTPS_PORT=443 (DNS do domínio apontando para a VPS)
docker compose up -d --build
docker compose exec api python -m app.cli create-admin --email voce@... --name "Seu Nome"
```

> Se a VPS já tiver outro proxy ocupando 80/443 (ex.: Traefik do n8n), não publique as portas
> do serviço `proxy`: encaminhe o domínio do proxy existente para ele. Isso será detalhado na Fase 5.

## Roadmap

- [x] **Fase 0 — Fundação:** monorepo, Docker, CI, login, layout, paleta de comandos, atalhos
- [ ] **Fase 1 — Núcleo CRM:** contatos, empresas, tags, campos personalizados, timeline, tarefas, CSV, deduplicação, busca
- [ ] **Fase 2 — Pipeline e Contratos:** kanban, forecast, templates, PDF, alertas, parcelas, MRR
- [ ] **Fase 3 — Captura e Integrações:** webhooks, formulários, API Keys, automações, n8n
- [ ] **Fase 4 — MCP e Busca de leads com IA**
- [ ] **Fase 5 — Endurecimento e deploy**

Decisões de arquitetura: [docs/decisions.md](docs/decisions.md) · Briefing: [docs/briefing.md](docs/briefing.md)
