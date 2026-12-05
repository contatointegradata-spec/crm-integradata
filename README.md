# CRM Integradata

CRM interno e exclusivo da **Integradata** (Patos de Minas - MG): contatos, empresas, pipeline,
contratos, captura de leads via n8n, importação de planilhas e integração MCP com o Claude.

> **Status:** Fase 3 concluída (captura, formulários, automações, relatórios, auditoria) e módulo **Marketing** (Meta: dashboard, campanhas, publicações, Lead Ads). Fase 4 concluída: MCP. A busca de leads e o follow-up foram removidos (ADR-063): a prospecção entra por importação de planilha em Empresas.
> Ver [roadmap](#roadmap) e [integrações](docs/integrations.md).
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
(definidos em `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD`). O seed também cria empresas,
contatos, tarefas, oportunidades, um template e um contrato ativo de exemplo em pt-BR (só se o
banco estiver vazio).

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
| `APP_TIMEZONE` | Fuso do negócio para "hoje"/"atrasada" nas tarefas (padrão `America/Sao_Paulo`) |
| `COMPANY_*` | Dados da Integradata usados nos contratos (`{{contratada.nome}}`, CNPJ, endereço, e-mail...) |
| `POSTGRES_*`, `DATABASE_URL` | Banco de dados |
| `REDIS_URL` | Redis (fila de jobs) |
| `SITE_ADDRESS` | `:80` local; o domínio em produção (HTTPS automático) |
| `HTTP_PORT` / `HTTPS_PORT` | Portas publicadas (local 8080/8443; VPS 80/443) |
| `SESSION_TTL_HOURS`, `LOGIN_MAX_ATTEMPTS` | Sessão e proteção do login |
| `SENTRY_DSN` | Monitoramento de erros (opcional) |
| `CAPTURE_RATE_LIMIT` | Envios por minuto aceitos no webhook de captura (por fonte e IP) |
| `WEBHOOK_TIMEOUT_SECONDS`, `WEBHOOK_ALLOW_PRIVATE_URLS` | Webhooks de saída: tempo máximo e proteção contra SSRF |

## Testes e qualidade

```bash
make lint   # ruff + mypy + eslint + prettier
make test   # pytest (SQLite em memória) + vitest
PW_CHANNEL=chrome make e2e   # E2E usando o Google Chrome instalado
# ou, com um Chromium já instalado: PW_EXECUTABLE_PATH=/caminho/do/chromium make e2e
```

O CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) roda em todo push e PR: lint, tipos,
testes do back em SQLite **e** em Postgres, validação das migrações (sobe/desce), testes e
build do front, validação do compose e build das imagens Docker.

## O que já dá para fazer (Fase 1)

- **Contatos e empresas**: cadastro rápido (diálogo) e ficha completa com **edição inline**
  (Enter salva, Esc cancela); vários e-mails/telefones com flag WhatsApp (link direto `wa.me`);
  status de relacionamento; responsável; LGPD (base legal, opt-in/opt-out com data); CNPJ validado
  (inclusive o alfanumérico); empresa vinculada (ou criada) pelo nome.
- **Listas** com busca sem acento (nome, e-mail, telefone, CNPJ, cidade), filtros na URL, visões
  salvas, ordenação, rolagem infinita, seleção em massa (tags, status, excluir com **desfazer**)
  e painel lateral para ver/editar sem sair da lista.
- **Tags** e **campos personalizados** (texto, número, moeda, data, lista, multisseleção, sim/não,
  URL) em Configurações.
- **Timeline** unificada (notas, ligações, reuniões, e-mails, WhatsApp e eventos automáticos);
  a da empresa inclui a dos contatos dela.
- **Tarefas** com tipo, prioridade, prazo (data + hora), recorrência e vínculo a contato/empresa;
  concluir com um clique registra na timeline. Tela **Hoje** com números do dia e agenda.
- **Importar CSV** (mapeamento de colunas, pré-visualização com erros por linha, pular/atualizar
  duplicados) e **exportar CSV** pronto para o Excel.
- **Duplicados**: encontra por e-mail, telefone, CNPJ ou nome parecido e **mescla** escolhendo o
  registro que fica.
- **Busca global** na paleta `Ctrl/⌘ + K` (contatos, empresas e tarefas).

## Fase 2: pipeline e contratos

- **Pipeline**: dois pipelines prontos (*Prospecção (outbound)* e *Projetos/Vendas*), etapas
  configuráveis (nome, cor, probabilidade, aberta/ganha/perdida) em Configurações. Seletor de
  pipeline no topo.
- **Kanban** com arrastar e soltar (otimista; volta sozinho se a API recusar), **Lista** com
  exportação CSV e **Previsão** (forecast ponderado pela probabilidade, por mês e por etapa).
- **Oportunidades** com valor único e/ou recorrente (MRR), previsão de fechamento, produtos,
  histórico de etapas e timeline. **Perdida** pede o motivo; **Ganha** oferece gerar o contrato.
- **Templates de contrato** no editor de texto rico (TipTap) com **variáveis**
  (`{{empresa.razao_social}}`, `{{valor}}`, `{{valor_extenso}}`, `{{vigencia_fim}}`...) e
  **cláusulas reutilizáveis**. Botão para criar um **modelo inicial** de prestação de serviços.
- **Contratos** numerados (`INT-2026-0001`), status rascunho → enviado → assinado → ativo →
  em renovação → encerrado/cancelado, **versões do texto** (travado após a assinatura) e **PDF**.
- **Parcelas**: geradas ao ativar (implantação parcelada + mensalidades até o fim da vigência),
  pagar com um clique, atrasadas em destaque.
- **Alertas diários** (worker): tarefas 30/15/7 dias antes do vencimento e do reajuste, status
  "em renovação", **renovação automática** (com novas mensalidades) e encerramento.
- **MRR/ARR**, contratos a vencer, parcelas atrasadas e **receita prevista × recebida** na tela de
  Contratos e no **Hoje**.

> O modelo inicial de contrato é genérico: revise com seu jurídico antes de usar com clientes.

## Interface

- **Ctrl/⌘ + K**: paleta de comandos · **/**: buscar · **?**: atalhos · **N**: novo · **[**: recolher menu
- **G** depois **H/C/E/P/O/T/A/L/R/S**: Hoje, Contatos, Empresas, Pipeline, Contratos, Tarefas,
  Captura, Relatórios, Configurações
- Tema: tokens em [`apps/web/src/styles/tokens.css`](apps/web/src/styles/tokens.css). Para trocar
  a cor da marca, edite `--color-brand*`.

## MCP (Claude)

Em andamento (Fase 4). Plano e instruções de conexão em [docs/mcp.md](docs/mcp.md).

## Deploy

Deploy contínuo para a VPS: todo push na `main` com CI verde vai para produção, com backup antes,
migrações automáticas, health check e **rollback automático** se a nova versão não subir.
Guia completo, incluindo a configuração única da VPS e dos secrets do GitHub: **[docs/deploy.md](docs/deploy.md)**.

Produção: **https://crm.integradata.app.br**, atrás do nginx compartilhado da VPS (rede `integradata_proxy`).

## Roadmap

- [x] **Fase 0 — Fundação:** monorepo, Docker, CI, login, layout, paleta de comandos, atalhos
- [x] **Fase 1 — Núcleo CRM:** contatos, empresas, tags, campos personalizados, timeline, tarefas, CSV, deduplicação, busca
- [x] **Fase 2 — Pipeline e Contratos:** kanban, forecast, templates, PDF, alertas, parcelas, MRR
- [x] **Fase 3 — Captura e Integrações:** webhooks de captura (log, reprocessar, idempotência), API Keys,
  webhooks de saída (HMAC + retentativas), n8n, formulários embutíveis, automações, relatórios, auditoria
- [x] **Marketing (Meta):** dashboard com ROAS real, campanhas com os 6 objetivos da Meta (site, WhatsApp, Messenger, Direct, ligações, app, vídeo, carrossel), públicos de remarketing/semelhantes, pixel + Conversions API, publicações FB/IG agendadas, Lead Ads e **clientes de tráfego** (contas separadas, relatório PDF/link, alertas) ([guia](docs/meta.md))
- [x] **Fase 4 — MCP** ([MCP](docs/mcp.md)); busca de leads removida depois ([importar empresas](docs/importar-empresas.md))
- [x] **Fase 5 — Endurecimento e deploy:** cabeçalhos de segurança no Caddy, backup diário automático
  (com cópia externa opcional via rclone), documentação dentro do CRM (menu **Documentação**, `G D`) e
  campanhas da Meta de todos os objetivos de Página/Instagram pelo assistente

Decisões de arquitetura: [docs/decisions.md](docs/decisions.md) · Briefing: [docs/briefing.md](docs/briefing.md)
