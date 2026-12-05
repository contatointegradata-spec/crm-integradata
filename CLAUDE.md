# CRM Integradata — contexto para agentes

> Briefing completo: [docs/briefing.md](docs/briefing.md). Decisões: [docs/decisions.md](docs/decisions.md).

## O que é
CRM **de uso exclusivo da Integradata** (software, automação, dados e growth, Patos de Minas - MG).
Single-tenant: sem multiempresa, cadastro público, billing ou planos.

## Como trabalhar
- Entregar em **fases** (seção 9 do briefing). Ao fim de cada fase: lint + testes + build,
  README/docs atualizados, commit, resumo para o dono. **Não avançar de fase sem o "segue" dele.**
- Commits pequenos em **Conventional Commits** (em inglês), com trailer de coautoria.
- Ambiguidade → escolher o mais simples e registrar ADR em `docs/decisions.md`.
  Perguntar só se for irreversível ou mudar o escopo.
- Segredos só em variáveis de ambiente; manter o `.env.example` completo e comentado.
- **UI e mensagens em pt-BR.** Código e commits em inglês.
- O dono programa em JavaScript/Python e prefere Vue; não domina TypeScript.
  Comentar os pontos não óbvios.

## Stack
- `apps/web`: Vue 3 (`<script setup>`, **JavaScript**), Vite, Vue Router, Pinia, TanStack Query,
  Tailwind 3.4 com tokens em `src/styles/tokens.css`, lucide-vue-next, auto-animate.
- `apps/api`: Python 3.12, FastAPI, SQLAlchemy 2 async, Alembic, Pydantic v2, ARQ.
  Um pacote por domínio em `app/modules/<m>/{models,schemas,service,router}.py` + `tests/`.
  Novo `models.py` → importar em `app/models.py`.
- Postgres 16 (pg_trgm, pgvector), Redis, Caddy, Docker Compose (`docker-compose.yml` na raiz).

## Convenções
- Front: chamadas da API em `src/lib/crm.js`; chaves do TanStack Query `['contacts', 'list', filtros]`,
  `['contacts', id]`, `['contacts', id, 'timeline']`. Componentes de domínio em `src/features/<m>/`.
- Validação BR (telefone E.164, CNPJ, UF, CEP, URL) em `app/core/validators.py` / `app/core/text.py`.
- Listas: paginação por cursor (`app/core/pagination.py`), busca por `search_text` normalizado.
- Dinheiro: `Numeric(14,2)` no banco, `Decimal` no Python, string decimal no JSON
  (`app/core/money.py`; no front `formatBRL`/`parseBRL` e `MoneyInput`).
- Scripts/CLI/worker precisam de `import app.models` (FKs entre módulos).
- Erros da API: `AppError(status, code, message)` → `{code, message, details}`.
- Rotas protegidas: `Depends(get_current_user)`; CSRF exigido automaticamente em métodos de escrita.
- Entidades principais: UUID, `created_at/updated_at`, soft delete (`deleted_at`), auditoria via
  `record_audit(...)`.
- Migrações Alembic sempre reversíveis; o CI roda upgrade → check → downgrade → upgrade.
- Visual: branco, tipografia Inter fina (300/400/500), bordas `#EDEEF1`, sombras só em popovers,
  transições de 120–200 ms, respeitar `prefers-reduced-motion`, AA e navegação por teclado.

## Comandos
`make help` · `make dev` · `make up` · `make test` · `make lint` · `make format` ·
`make migrate` · `make seed` · `make create-admin email=... name=...` · `make e2e`

Deploy: push na `main` → CI → workflow `Deploy` (SSH, sem registry). Ver `docs/deploy.md`.
Migrações precisam ser compatíveis com a versão anterior (o rollback só volta o código).

## Estado atual
- [x] Fase 0: fundação (auth, layout, paleta Ctrl+K, atalhos, CI, Docker)
- [x] Fase 1: núcleo CRM (contatos, empresas, tags, campos personalizados, timeline, tarefas,
  CSV, duplicados, busca)
- [x] Fase 2: pipeline e contratos (kanban, forecast, templates TipTap, PDF WeasyPrint, parcelas,
  alertas diários no worker, MRR)
- [x] Fase 3: captura (`modules/capture`, `ingest()` reutilizável), API Keys (`modules/api_keys`,
  Bearer em `get_current_user`), webhooks de saída (`modules/webhooks`, `emit_event` nos services +
  job `deliver_webhooks`), formulários embutíveis (`modules/forms`, assets em `forms/assets/`),
  automações (`modules/automations`, enfileiradas pelo `emit_event`), relatórios
  (`dashboard/reports.py`), auditoria (`GET /audit`), troca de senha
- [x] Marketing (Meta) — `modules/marketing` (client em `meta/client.py`, token Fernet em
  `core/crypto.py`), menu com submenu (Dashboard, Campanhas, Publicações, Públicos, Pixel),
  Lead Ads → captura, jobs `sync_meta` (hora), `publish_posts` e `send_capi` (minuto).
  Catálogo de objetivos ODAX em `marketing/goals.py` (assistente em 6 passos, vídeo/carrossel),
  Conversions API em `capi.py` (fila `meta_capi_events`, chamada pelo `emit_event`), públicos em
  `audiences.py`. Clientes de tráfego: `marketing_accounts` (`accounts.py` com ContextVar pelo
  header `X-Marketing-Account`, `accounts_router.py`, `reports.py` com PDF/link). Guia: `docs/meta.md`
- [x] Fase 4: MCP em `/mcp` (`app/mcp/`, SDK `mcp` 2.x, API Key, ver `docs/mcp.md`)
- [x] Leads no CRM (sem planilhas do n8n): funil `modules/conversations` (etapa Qualificado,
  `/conversations/*`, `/imports/leads-sheet`), catálogo `modules/catalog`, Google Agenda
  `modules/google` (OAuth pelo botão, `/calendar/availability`, `/calendar/meetings` com Meet),
  captura aceita API Key. n8n: 01 prospecção, 02 atendimento, 05 site, 08 prospecção pelo CRM (automação
  "Contato criado" + tag Prospectar), 99 migração. Guia: `docs/whatsapp-leads.md`
- [x] Fase 5: endurecimento e deploy — headers no Caddy (XFO só no web, formulários embutíveis),
  cron de backup instalado pelo `remote-deploy.sh` (+ rclone opcional), página `/documentacao`
  (conteúdo em `apps/web/src/features/docs/content/*.md`, atualizar junto com cada feature),
  assistente de campanhas com 9 objetivos (`marketing/campaigns.py` `GOALS`)
- [x] Assistente IA (`modules/assistant`, `/assistente`): Claude com as tools do MCP em processo,
  escrita só após "Executar" (`approve`), histórico no navegador (ADR-059)
- [x] Vendas (`modules/sales`, `/vendas`): webhooks assinados da Kiwify e da Shopify → contato,
  oportunidade ganha/perdida, `Purchase` na CAPI, eventos `sale.*` (ADR-060, docs `19-vendas.md`)
- [x] Removidos (ADR-063): busca de leads (`modules/leads`, Google Places) e follow-up
  (`modules/followups`, evento `followup.due`, fluxo 07). Prospecção é feita fora e entra por
  Empresas › Importar (CSV; formato em `docs/importar-empresas.md`)
- [x] Prospecção por nicho (`modules/prospecting`, `/prospeccao`, ADR-064): nicho = tag + roteiro;
  gatilho `company.tagged` (emitido por `companies.service.emit_tagged`) → ação `prospect_whatsapp`
  → fila `prospect_items`; job `prospect_dispatch` (minuto) emite `prospect.due` com ritmo/janela/
  limite e modo teste; n8n 09 confirma em `/prospecting/items/{id}/sent|skipped|failed`;
  `niche` no resumo do lead (`conversations.summary`) para o agente 02. Docs `20-prospeccao.md`
- [x] Estúdio de conteúdo (`marketing/studio.py`, `/marketing/estudio`, ADR-065): perfil de marca por
  conta, Claude gera posts em lote (rascunhos com `social_posts.studio`), artes 1080x1350 no Pillow
  (`marketing/cards.py`, fonte Inter em `marketing/fonts`), agendamento em massa. Docs `21-estudio.md`
