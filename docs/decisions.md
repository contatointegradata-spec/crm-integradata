# Decisões de arquitetura (ADRs)

Registro curto das decisões tomadas. Formato: contexto → decisão → consequência.
Para mudar uma decisão, adicione um ADR novo que substitua o anterior.

---

## ADR-001 — Stack e monorepo
**Data:** 2026-11-29 · **Status:** aceito

Vue 3 + Vite no front, FastAPI + SQLAlchemy 2 (async) + Alembic no back, PostgreSQL 16
(pg_trgm + pgvector), Redis + ARQ, Docker Compose com Caddy. Tudo em um monorepo
(`apps/web`, `apps/api`). É a stack definida no briefing, alinhada ao que o dono já domina
(JavaScript, Python, Vue, Docker na VPS Hostinger).

## ADR-002 — JavaScript (não TypeScript) no front
**Data:** 2026-11-29 · **Status:** aceito

O dono ainda não domina TypeScript. O front usa JavaScript com JSDoc nos pontos onde o tipo
ajuda (ex.: `lib/api.js`). O back usa type hints + mypy, que já são Python normal.
**Consequência:** migrar para TS depois é possível arquivo a arquivo (Vite suporta os dois).

## ADR-003 — Tailwind CSS 3.4 (config em JS)
**Data:** 2026-11-29 · **Status:** aceito

O briefing pede tokens em variáveis CSS **e** no `tailwind.config`. O Tailwind 3.4 tem esse
modelo (`tailwind.config.js`). As cores são canais RGB em `src/styles/tokens.css`, referenciados
no config como `rgb(var(--color-x) / <alpha-value>)`: o tema muda em um lugar só.
**Consequência:** migração para Tailwind 4 (config em CSS) fica para quando houver ganho claro.

## ADR-004 — Componentes próprios primeiro; Radix Vue/shadcn-vue quando precisar
**Data:** 2026-11-29 · **Status:** aceito

Na Fase 0 os componentes são poucos e simples (botão, input, tooltip, diálogo, toast, paleta).
Escrevê-los à mão deixa o visual exatamente no estilo "branco e fino" e evita dependências.
Primitivas complexas (select com busca, date picker, popover posicionado, menu de contexto)
entram com Radix Vue/shadcn-vue a partir da Fase 1.

## ADR-005 — Sessão por cookie httpOnly + token CSRF ligado à sessão
**Data:** 2026-11-29 · **Status:** aceito

- Login gera um token opaco aleatório, enviado no cookie `crm_session`
  (`HttpOnly`, `SameSite=Lax`, `Secure` em produção). No banco fica só o **SHA-256** do token.
- Cada sessão tem um `csrf_token`, devolvido no JSON de `/auth/login` e `/auth/me`. O front envia
  `X-CSRF-Token` em todo POST/PUT/PATCH/DELETE (padrão *synchronizer token*).
- O próprio login não exige CSRF: a proteção vem de `SameSite=Lax` + rate limit.
- Sem JWT: sessão no banco permite revogar na hora (logout, desativar usuário).
- API Keys (Fase 3) usam `Authorization: Bearer` e dispensam CSRF.

## ADR-006 — Rate limit de login em memória
**Data:** 2026-11-29 · **Status:** aceito (provisório)

Hoje a API roda em um único processo, então uma janela deslizante em memória
(`app/core/rate_limit.py`) resolve: 10 falhas por IP+e-mail a cada 15 min (configurável).
**Consequência:** ao rodar várias réplicas/workers, ou quando entrarem os limites de
webhooks/MCP (Fases 3 e 4), troca-se por implementação em Redis com a mesma interface.

## ADR-007 — Front e API na mesma origem
**Data:** 2026-11-29 · **Status:** aceito

Em produção o Caddy serve o front e encaminha `/api`, `/docs`, `/healthz`, `/readyz` e `/mcp`
para a API. Em dev o Vite faz o mesmo papel (proxy). Assim não há CORS nem cookies
*cross-site*. `CORS_ORIGINS` existe só para casos excepcionais.

## ADR-008 — `docker-compose.yml` na raiz
**Data:** 2026-11-29 · **Status:** aceito

O briefing sugere os arquivos de compose em `infra/`, mas também pede que `docker compose up`
suba tudo. Com o arquivo principal na raiz, o comando funciona sem flags e o `.env` da raiz é
lido automaticamente para interpolação. O override de desenvolvimento
(`infra/docker-compose.dev.yml`), o `Caddyfile` e os scripts ficam em `infra/`.

## ADR-009 — Testes do back em SQLite; CI também em Postgres
**Data:** 2026-11-29 · **Status:** aceito

Os testes rodam em SQLite em memória por padrão (rápido, sem Docker). Os modelos usam tipos
portáveis (`Uuid`, `JSON` com variante `JSONB`). O CI roda a suíte também contra Postgres real
(`TEST_DATABASE_URL`) e valida as migrações: upgrade → `alembic check` → downgrade → upgrade.
**Consequência:** recursos exclusivos do Postgres (pg_trgm, pgvector, busca full-text) terão
testes marcados para rodar só em Postgres a partir da Fase 1.

## ADR-010 — ARQ para jobs em background
**Data:** 2026-11-29 · **Status:** aceito

ARQ é assíncrono nativo (combina com FastAPI/SQLAlchemy async), usa o Redis já existente e
tem bem menos peças que o Celery. Retentativas com backoff atendem webhooks de saída.

## ADR-011 — npm como gerenciador de pacotes do front
**Data:** 2026-11-29 · **Status:** aceito

É o padrão do Node, já vem instalado e é o que a imagem Docker usa (`npm ci`).

## ADR-012 — Login aceita domínios internos (sem `EmailStr`)
**Data:** 2026-11-29 · **Status:** aceito

O `email-validator` rejeita domínios especiais como `.local`, usados no admin de
desenvolvimento. No login basta comparar com o cadastro, então a validação é só de formato
básico (`algo@algo`). A validação estrita fica nos cadastros de contatos (Fase 1).

## ADR-013 — Versões das bibliotecas
**Data:** 2026-11-29 · **Status:** aceito

Instaladas as versões estáveis mais recentes no dia: Vue 3.5, Vue Router 5, Pinia 4, Vite 8,
Vitest 5, ESLint 10, FastAPI 0.165, SQLAlchemy 2.0, Pydantic 2.14. O `package-lock.json` trava
o front; no back os limites ficam no `pyproject.toml` (lock com `pip-tools`/`uv` pode entrar na
Fase 5, junto do deploy).

## ADR-014 — Deploy por SSH com imagens prontas (sem registry)
**Data:** 2026-11-29 · **Status:** aceito

O GitHub Actions constrói as imagens (com cache), faz `docker save | gzip`, envia por `scp` para
a VPS e roda `infra/deploy/remote-deploy.sh` (backup → `up` → espera `/readyz` → rollback se falhar).
Alternativas descartadas:
- **GHCR/Docker Hub:** em repositório privado, a cota gratuita de armazenamento/transferência de
  pacotes é pequena e um bloqueio de cota travaria os deploys; exigiria também token de leitura na VPS.
- **Build na VPS (git pull):** exigiria deploy key e código-fonte na VPS, e o build (npm, pip)
  disputaria CPU/memória com o n8n e a Evolution API.
**Consequência:** cada deploy transfere ~100 MB; a VPS guarda só a versão atual e a anterior
(rollback instantâneo). O `.env` de produção existe apenas na VPS, criado pelo
`infra/deploy/bootstrap-vps.sh`, que também detecta se já há Traefik/Nginx nas portas 80/443.

## ADR-015 — Encaixe no nginx compartilhado da VPS
**Data:** 2026-11-29 · **Status:** aceito

A VPS da Integradata já tem o `clinicmedia_nginx` (80/443) servindo vários projetos pela rede
Docker `integradata_proxy`, com os blocos de cada domínio em `/root/clinicmedia/nginx.conf`.
O CRM segue o mesmo padrão: o Caddy interno entra nessa rede com o apelido `integradata-crm`
(sem publicar portas) e `infra/deploy/setup-crm-nginx.sh` insere o bloco do domínio, com backup,
`nginx -t` e restauração automática. Os secrets do GitHub seguem o padrão dos outros repositórios
(`VPS_HOST`, `VPS_USER=root`, `VPS_SSH_KEY`). O transporte das imagens continua por SSH (ADR-014),
sem GHCR, porque o CRM é privado e não deve consumir a cota de pacotes privados da conta.
