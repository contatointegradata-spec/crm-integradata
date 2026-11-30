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

## ADR-016 — E-mails e telefones em tabelas próprias; campos personalizados em JSON
**Data:** 2026-11-30 · **Status:** aceito

Contato tem vários e-mails e telefones (`contact_emails`, `contact_phones`), cada um com índice:
a deduplicação, a importação e a captura (Fase 3) procuram "quem tem este e-mail/telefone"
direto no banco. Telefones são gravados em **E.164** (`+5534999990000`), e-mails em minúsculas.
Já os **campos personalizados** ficam numa coluna JSON (`custom_fields`) de cada registro, com a
definição (tipo, opções, obrigatório) em `custom_field_definitions`. A validação/conversão
(ex.: "1.234,56" → 1234.56, "31/12/2026" → 2026-12-31) é feita no service.
**Consequência:** filtrar por campo personalizado exige consulta JSON (fica para quando houver
necessidade real); a chave do campo (`key`) não muda depois de criada.

## ADR-017 — Busca por `search_text` normalizado + pg_trgm
**Data:** 2026-11-30 · **Status:** aceito

Cada contato/empresa guarda um `search_text` sem acentos e em minúsculas (nome, e-mails,
telefones com e sem DDI, CNPJ formatado e cru, cidade, empresa...). A busca exige que todas as
palavras apareçam (`LIKE`), o que funciona igual no SQLite dos testes. No Postgres há índice
GIN trigram nessa coluna e a busca global também aceita erros de digitação (`word_similarity`).
Alternativa descartada: extensão `unaccent` + full-text, que não roda no SQLite e complica os testes.

## ADR-018 — CSV lido no navegador; API recebe linhas mapeadas com pré-visualização
**Data:** 2026-11-30 · **Status:** aceito

O front lê o arquivo (detecta `;`/`,`, UTF-8 ou Windows-1252), o usuário mapeia as colunas e a
API recebe JSON `{rows, dry_run, on_duplicate}`. Com `dry_run=true` tudo é validado e revertido:
o relatório mostra o que seria criado/atualizado/pulado e os erros por linha. Cada linha roda num
SAVEPOINT, então uma linha ruim não derruba as outras. Limite de 5.000 linhas por envio.
**Consequência:** sem upload de arquivo no servidor (nada de multipart/arquivos temporários).
Importações maiores podem virar job no ARQ depois.

## ADR-019 — "Visões" (filtros salvos) no navegador
**Data:** 2026-11-30 · **Status:** aceito (provisório)

Com um único usuário, salvar visões no `localStorage` resolve sem tabela nova. Os filtros
também ficam na URL, então dá para favoritar/compartilhar uma lista filtrada.
**Consequência:** visões não acompanham o usuário em outro computador; quando houver mais
pessoas usando, migra-se para uma tabela `saved_views`.

## ADR-020 — Prazo de tarefa como data + hora opcional, no fuso do negócio
**Data:** 2026-11-30 · **Status:** aceito

`due_date` (DATE) + `due_time` (TIME, opcional) em vez de um timestamp: uma tarefa "para hoje"
não muda de dia por conversão de fuso. "Hoje", "atrasada" e a recorrência usam
`APP_TIMEZONE` (padrão `America/Sao_Paulo`), não o UTC do servidor. Concluir uma tarefa
recorrente cria a próxima a partir do **prazo** (pulando datas já passadas).

## ADR-021 — Deduplicação por critérios exatos + nome parecido, mescla manual
**Data:** 2026-11-30 · **Status:** aceito

Grupos de duplicados vêm de mesmo e-mail/telefone (contatos), mesmo CNPJ/telefone/place_id
(empresas) e nome parecido (`similarity ≥ 0,6` no Postgres; nome idêntico sem acento no
SQLite). Empresas com nome parecido só contam na mesma cidade. A mescla é sempre manual: o
usuário escolhe o registro que fica; campos vazios dele são preenchidos pelos outros, listas
(e-mails, telefones, tags) são somadas, timeline e tarefas são movidas, e os outros vão para a
lixeira. Em LGPD, **opt-out sempre vence** na mescla.
**Consequência:** a comparação de nomes é O(n²); acima de 20 mil registros ela é pulada
(ficam só os critérios exatos) até virar um job em segundo plano.

## ADR-022 — CNPJ alfanumérico
**Data:** 2026-11-30 · **Status:** aceito

Desde julho/2026 a Receita emite CNPJ com letras nas 12 primeiras posições. A validação aceita
os dois formatos (mesmo módulo 11, valor do caractere = código ASCII − 48) e a coluna guarda
14 caracteres sem máscara.

## ADR-023 — Componentes próprios também na Fase 1 (revê ADR-004)
**Data:** 2026-11-30 · **Status:** aceito

Os componentes que a Fase 1 pediu (select, combobox de empresa, seletor de tags, painel lateral,
edição inline, tabela) ficaram simples o bastante para escrever à mão com `<select>` e
`<input type="date">` nativos, mantendo o visual leve e sem dependência nova. Radix Vue continua
a opção quando surgir algo realmente complexo (date-range, menu de contexto, drag & drop da Fase 2).
