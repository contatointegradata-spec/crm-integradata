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

## ADR-024 — Kanban carrega o pipeline inteiro (sem cursor)
**Data:** 2026-12-01 · **Status:** aceito

`GET /opportunities` devolve a lista completa (limite padrão 500, máx. 2.000) na ordem do kanban,
em vez de paginar por cursor: cada coluna precisa de todos os seus cards e dos totais. A ordem
dentro da coluna é um `position` float (inserir entre dois cards = média das posições, sem
renumerar). O arrasto usa SortableJS em modo ponteiro (`forceFallback`) e atualização otimista;
se a API recusar, a lista é recarregada.
**Consequência:** com milhares de oportunidades abertas num pipeline, filtrar por responsável/
período no kanban passa a ser necessário (ganhas/perdidas antigas podem sair da visão).

## ADR-025 — Contratos: texto como HTML sanitizado, PDF com WeasyPrint
**Data:** 2026-12-01 · **Status:** aceito

Templates são editados no TipTap (HTML) com variáveis `{{chave}}`. Ao criar o contrato, as
variáveis são trocadas pelos dados (escapados) e o **texto final fica gravado no contrato** — mudar
o template depois não altera contratos existentes. Todo HTML passa por `nh3` (lista de tags,
`style` só com `text-align`). O PDF é gerado no servidor com WeasyPrint, sem acesso a recursos
externos (`url_fetcher` bloqueia tudo). O texto só pode ser editado em rascunho/enviado; cada
alteração gera uma versão (`contract_versions`).
**Consequência:** a imagem da API instala pango/harfbuzz (o build falha se faltar); assinatura
eletrônica (Autentique/ClickSign) entra depois atrás de um `SignatureProvider`.

## ADR-026 — Numeração INT-AAAA-NNNN com contador travado
**Data:** 2026-12-01 · **Status:** aceito

Tabela `contract_counters(year, last_number)` lida com `SELECT ... FOR UPDATE` dentro da
transação que cria o contrato: dois contratos simultâneos nunca pegam o mesmo número, e números
de contratos excluídos não são reaproveitados.

## ADR-027 — Alertas de contrato no worker (ARQ cron), idempotentes
**Data:** 2026-12-01 · **Status:** aceito

Todo dia às 07:05 (Brasília) o worker roda `run_alerts`: cria uma tarefa no menor limite atingido
(30/15/7 dias) para vencimento e reajuste, marca "em renovação" a 30 dias, renova automaticamente
(estende a vigência e lança as mensalidades) ou encerra quando a vigência acaba. A tabela
`contract_alerts` registra o que já virou tarefa, então rodar de novo não duplica. Também roda ao
subir o worker e por `POST /contracts/alerts/run`.
**MRR** = soma do valor mensal dos contratos ativos/em renovação. **Receita prevista** = parcelas
por vencimento; **realizada** = pagamentos pela data do pagamento. As cores do gráfico
(azul/laranja) passaram no validador de daltonismo; como o laranja tem contraste < 3:1, o gráfico
tem sempre a opção "Ver tabela".

## ADR-028 — Dinheiro como Decimal/Numeric e string no JSON
**Data:** 2026-12-01 · **Status:** aceito

Valores monetários usam `Numeric(14,2)` no banco, `Decimal` no Python (arredondamento comercial
em `app/core/money.py`) e trafegam como string (`"1500.00"`) — float erraria centavos. No front,
`MoneyInput` aceita "1.500,00" e entrega a string decimal; `formatBRL` exibe.

## ADR-029 — Identidade visual: grafite e logo do infinito
**Data:** 2026-12-01 · **Status:** aceito (substitui a sugestão de cor do ADR-003)

A pedido do dono, a cor de marca deixa de ser o roxo `#4F46E5` e passa a ser grafite
(`--color-brand` `#3F3F46`, hover `#18181B`; branco sobre ela tem contraste 10:1). O "i" vira o
infinito da Integradata em preto, cinza e branco (`AppLogo.vue` e `public/favicon.svg`), redesenhado
em SVG. Para usar o vetor oficial, basta trocar esses dois arquivos.

## ADR-030 — Captura de leads: token por fonte, idempotência e "atualiza em vez de duplicar"
**Data:** 2026-12-01 · **Status:** aceito

Cada origem de leads (site, prospecção do n8n, Meta...) é uma `CaptureSource` com identificador
na URL (`POST /api/v1/capture/webhook/{slug}`) e token próprio no header `X-Capture-Token`. Só o
SHA-256 do token fica no banco (mostrado uma vez; dá para gerar outro). Um token por fonte deixa
revogar uma origem sem afetar as outras e mostra no log de onde veio cada lead.

- **Idempotência:** `Idempotency-Key` (ou `external_id`) única por fonte (constraint no banco).
  Reenvio com a mesma chave devolve o resultado anterior (HTTP 200, `replayed: true`); se o
  anterior deu erro, o reenvio reaproveita o mesmo registro do log.
- **Duplicados:** contato com o mesmo e-mail/telefone é **atualizado** (tags, telefone/e-mail
  novos, nota na timeline), nunca sobrescrito nem duplicado. Oportunidade só é criada se o
  contato não tiver uma aberta; a tarefa de primeiro contato só nasce junto com contato ou
  oportunidade novos.
- **Erros:** o envio é guardado com o payload bruto e a mensagem, e pode ser **reprocessado**.
- Mapeamento por apelidos fixos (`nome`/`name`, `whatsapp`/`telefone`/`phone`...) em vez de uma
  tela de mapeamento: cobre o site e o n8n hoje; mapeamento configurável fica para quando houver
  uma origem que precise.
- Rate limit em memória (`CAPTURE_RATE_LIMIT` por minuto, por fonte e IP), como o do login (ADR-006).

## ADR-031 — API Keys com escopos simples (leitura/escrita)
**Data:** 2026-12-01 · **Status:** aceito

Chaves `crm_<prefixo>_<segredo>` no header `Authorization: Bearer`, com hash SHA-256 no banco e
o prefixo visível na tela. Escopos só `read` e `write` (mais simples de entender e suficiente para
um único usuário; dá para refinar por recurso depois). A requisição age **em nome de quem criou a
chave** (responsável e auditoria). Bearer dispensa CSRF (não há cookie). Gerenciar chaves e
webhooks exige sessão de administrador no navegador (`require_session_admin`): uma chave nunca
cria outra chave. O "último uso" é gravado no máximo uma vez por minuto.

## ADR-032 — Webhooks de saída entregues pelo worker, com HMAC e retentativas
**Data:** 2026-12-01 · **Status:** aceito

`emit_event(...)` grava uma `WebhookDelivery` pendente **na mesma transação** da mudança (se ela
for desfeita, o evento some junto). Depois do commit, `get_db` pede ao worker (ARQ) para enviar;
o worker também varre as pendentes a cada minuto, então um Redis fora do ar só atrasa o envio.
Cada envio leva `X-CRM-Event`, `X-CRM-Delivery` e `X-CRM-Signature: sha256=<HMAC do corpo>`.
Falhou: tenta de novo após 1 min, 5 min, 15 min, 1 h e 4 h; depois marca como falha (dá para
reenviar pela tela). O segredo fica legível no banco para o admin conseguir configurar o n8n
(trade-off aceito: quem lê o banco já tem os dados de todo o CRM). Proteção contra SSRF: só
destinos que resolvem para IP público (`WEBHOOK_ALLOW_PRIVATE_URLS` libera rede interna) e só
https em produção; redirecionamentos não são seguidos.

## ADR-033 — Formulários embutíveis reaproveitam a captura
**Data:** 2026-12-02 · **Status:** aceito

Um formulário não tem regras próprias: ele aponta para uma **fonte de captura**, e cada envio passa
por `capture.service.ingest` (o mesmo caminho do webhook do n8n). Assim deduplicação, oportunidade,
tarefa, log com "Reprocessar" e webhooks de saída valem igual para todas as origens.
A página do formulário é HTML autônomo servido pela API (`/api/v1/forms/public/{slug}`), sem
dependências externas, liberada para iframe com `Content-Security-Policy: frame-ancestors *` (as
demais rotas continuam com `X-Frame-Options: DENY`). O embed (`embed.js`) só cria o iframe e repassa
UTMs, página e referrer; a altura se ajusta por `postMessage`. Por ser iframe, o envio é na mesma
origem da API e não precisa de CORS. Anti-spam: campo isca (`website`), rate limit por IP e
idempotência por envio (`_id` gerado no navegador).

## ADR-034 — Automações simples rodam no worker, enfileiradas pelo emit_event
**Data:** 2026-12-02 · **Status:** aceito

Regras "quando → se → então" ficam em `automations` (gatilho, condições em E, ações em ordem).
`emit_event` (ADR-032) também cria uma `AutomationRun` pendente para cada regra ativa do gatilho,
na mesma transação; o job `deliver_webhooks` roda primeiro as automações e depois os webhooks.
Executar fora da requisição mantém a tela rápida e isola falhas (uma ação que falha desfaz as
anteriores da mesma execução via SAVEPOINT e fica registrada com status "erro").
Uma ação pode gerar novos eventos (ex.: mover etapa); essas execuções herdam `depth + 1` e param em
3, para evitar ciclos. Gatilhos de agenda (tarefa atrasada, contrato a vencer em 30 dias) vêm do job
diário `automation_schedule`, com `dedupe_key` única para não repetir no mesmo dia/contrato.
Sem canvas de propósito: fluxos com várias etapas continuam no n8n (ação "Chamar webhook").

## ADR-035 — Relatórios calculados em Python sobre consultas simples
**Data:** 2026-12-02 · **Status:** aceito

O volume do CRM é pequeno (uso interno), então os relatórios agregam em Python a partir de
consultas diretas, em vez de SQL específico do Postgres. Ganho: o mesmo código roda no SQLite dos
testes e fica legível para o dono. O funil é **cumulativo**: uma oportunidade ganha (ou numa etapa
mais adiante) conta como tendo passado pelas etapas abertas anteriores, mesmo que tenha pulado
alguma no kanban. O tempo por etapa usa `seconds_in_previous` do histórico de etapas.
O CSV é gerado no navegador (`;` e BOM, para abrir certo no Excel em pt-BR).

## ADR-036 — Meta por System User, sem OAuth público
**Data:** 2026-12-02 · **Status:** aceito

O CRM é de uma empresa só e gerencia apenas os ativos da própria Integradata. Pela documentação da
Meta (Marketing API › Authorization), nesse caso o acesso *standard* a `ads_read`/`ads_management`
basta e não há App Review; para software de servidor a Meta recomenda **System User**. Então: um
token de System User (sem expiração) + App Secret colados pelo admin, guardados com Fernet
(`app/core/crypto.py`, `ENCRYPTION_KEY`). Toda chamada leva o token no header `Authorization` (nunca
na URL, para não vazar em logs) e `appsecret_proof`. Sem multiempresa nem "Login com Facebook" — se
um dia o CRM atender clientes, aí entra OAuth + App Review (fora do escopo, ver CLAUDE.md).

## ADR-037 — Campanhas criadas sempre pausadas, com desfazer
**Data:** 2026-12-02 · **Status:** aceito

O assistente cria campanha → conjunto → criativo → anúncio, todos `PAUSED`. Ativar é uma ação
separada, só de admin, com confirmação e auditoria. Se uma etapa falhar, apagamos (DELETE) o que já
foi criado, do fim para o começo; o que não der para apagar fica pausado (sem custo). Orçamento só no
conjunto (sem orçamento de campanha), para o "editar orçamento" ser um campo só.

## ADR-038 — Espelho local da Meta + sincronização horária
**Data:** 2026-12-02 · **Status:** aceito

Campanhas, conjuntos, anúncios e métricas diárias por campanha ficam copiados no banco
(`meta_*`). As telas leem do banco (rápidas e sem gastar limite da API); o job `sync_meta` roda a
cada hora e recalcula os últimos `META_INSIGHTS_DAYS` dias (a Meta ajusta números recentes). O
painel junta essas métricas com as capturas do CRM (por `utm_id` = id da campanha, `utm_campaign`
= nome, ou fonte "Meta Lead Ads") para mostrar CPL, CAC e ROAS reais.

## ADR-039 — Imagens servidas pelo próprio CRM e agendamento pelo worker
**Data:** 2026-12-02 · **Status:** aceito

A API de publicação do Instagram exige uma **URL pública** de imagem **JPEG** e não tem agendamento.
O CRM converte cada upload para JPEG (Pillow), guarda em `MEDIA_DIR` (volume Docker `media`) e serve
em `/api/v1/media/{token}.jpg` com token aleatório de 24 bytes. O upload vai como bytes no corpo
(sem `multipart`, sem dependência nova). O agendamento é do worker (`publish_posts`, todo minuto),
igual para Facebook e Instagram; falha num canal não desfaz o outro (status "publicada em parte").

## ADR-040 — MCP sem estado, autenticado por API Key, sem ações destrutivas
**Data:** 2026-12-02 · **Status:** aceito

O servidor MCP usa o SDK oficial `mcp` 2.x (`MCPServer`) montado no próprio FastAPI em `/mcp`,
transporte streamable HTTP **sem estado** (`stateless_http`, respostas JSON): cada requisição é
independente, o que funciona atrás do Caddy e com vários workers. Um wrapper ASGI (`app/mcp/asgi.py`)
valida a API Key (`Authorization: Bearer crm_...`), aplica rate limit por chave e guarda quem chama
numa `ContextVar`; as tools abrem a sessão do banco pela mesma `get_db` das rotas (os testes a
substituem). As tools chamam os services do CRM (mesmas validações da tela), escrita exige escopo
`write` e é auditada como `mcp.<tool>`. Por segurança não há tool de excluir, e campanhas da Meta só
podem ser **pausadas** e com `confirm=true` — nunca ativadas (isso gasta dinheiro). Erros do CRM
viram `ToolError` com a mensagem em português, para o modelo entender e corrigir.

## ADR-041 — Busca de leads: Claude (SDK oficial) + Google Places, importação pela captura
**Data:** 2026-12-02 · **Status:** aceito

A interpretação do pedido e a qualificação usam o SDK oficial `anthropic` (2.x) com **saídas
estruturadas** (`beta.messages.parse` com modelos Pydantic), modelo `claude-opus-5-5` e
`fallbacks: "default"`. Esforço: `low` para interpretar e `medium` para qualificar. A descoberta usa
a Places API (New) com *field mask* mínimo e cache de 30 dias por consulta, para não pagar duas vezes.
Os filtros (sem site, telefone, Instagram, avaliações) rodam no CRM, de forma determinística. A IA só
dá nota e sugere a mensagem. Importar passa por `capture.ingest` (fonte "busca-ia"), então dedup,
tarefa de primeiro contato, automações e webhooks funcionam como em qualquer lead. Orçamento mensal
configurável bloqueia novas buscas ao estourar. Testes simulam Claude (`httpx2.MockTransport`, o
transporte do SDK 2.x) e Google (`httpx.MockTransport`), sem nenhuma chamada real.

## ADR-042 — Leads no CRM: o CRM decide o follow-up, o n8n escreve e envia
**Data:** 2026-12-02 · **Status:** aceito

A planilha "Integradata - CRM" (abas Leads e Serviços) deixa de ser usada pelos fluxos do n8n. O
funil do WhatsApp vira etapas do pipeline "Prospecção (outbound)" (nova etapa **Qualificado**,
migração 0008) e o n8n chama `/conversations/inbound|outbound|qualify` e `/services`. O follow-up e
o remarketing ficam no CRM como **cadências** (`modules/followups`): passos com espera + objetivo,
horário comercial, limite diário (`FOLLOWUP_DAILY_LIMIT`, protege o número do WhatsApp) e parada
automática quando o lead responde, chega em "Reunião agendada", é ganho/perdido ou pede opt-out.
O job `followups_due` emite o evento `followup.due` (webhook assinado com HMAC); o fluxo 07 do n8n
escreve a mensagem com IA, envia pela Evolution e confirma em `/followups/{id}/sent` (ou `/failed`).
Sem confirmação em 2 h o CRM reenvia o evento (até 3 vezes). Assim o envio continua no n8n, onde
já estão a Evolution e o agente, e as regras (quando e para quem) ficam num lugar só, testado.

## ADR-043 — Migração da planilha pelo n8n, idempotente
**Data:** 2026-12-02 · **Status:** aceito

O servidor do CRM não recebe acesso ao Google Sheets: um fluxo de uso único ("99 - Migrar planilha →
CRM") lê as abas com a credencial que o n8n já tem e envia para `POST /imports/leads-sheet` e
`POST /services/bulk`. A importação acha o contato pelo telefone (com ou sem o 9), só move a
oportunidade para a frente e grava uma nota "Importado da planilha (linha N)"; rodar de novo pula as
linhas já importadas. Leads migrados **não** entram em cadência, para não disparar mensagens em massa.

## ADR-044 — Google Agenda por OAuth no CRM (não mais nos nós do n8n)
**Data:** 2026-12-02 · **Status:** aceito

A agenda é conectada uma vez no CRM (OAuth2 "Aplicativo da Web", escopos `calendar.events` e
`calendar.readonly`, `access_type=offline`), com o refresh token criptografado (Fernet). O `state`
do OAuth é assinado com a `SECRET_KEY` e expira em 10 minutos. Chamamos a Calendar API v3 por HTTP
(`httpx`), sem o SDK do Google: são só três operações (FreeBusy, inserir evento com
`conferenceDataVersion=1` para criar o Meet, listar eventos do dia) e assim os testes simulam tudo
com `httpx.MockTransport`. O agente do n8n só vê `/calendar/availability` e `/calendar/meetings`,
que também cuidam do CRM (tarefa, etapa "Reunião agendada", fim do follow-up), então os nós de
Google Calendar e a credencial Google do n8n deixam de ser necessários para o atendimento.

## ADR-046 — Cliente OAuth do Google cadastrado pela tela
**Data:** 2026-12-02 · **Status:** aceito

Para conectar o Google com um botão, como a Meta, sem editar o servidor, o Client ID e o Client
Secret podem ser salvos em Configurações › Integrações. Eles ficam na própria `google_connections`
(segredo criptografado com Fernet) e têm prioridade sobre `GOOGLE_OAUTH_*` do `.env`, que continua
como alternativa. Desconectar apaga só o token da conta e mantém o cliente, para reconectar com um
clique. Trocar o Client ID invalida o token anterior. Só um administrador logado (sessão, não
API Key) salva o cliente ou inicia a conexão.

## ADR-047 — Captura aceita API Key com escopo write
**Data:** 2026-12-02 · **Status:** aceito

`POST /capture/webhook/{slug}` continua aceitando o token da fonte (`cap_…`) e passa a aceitar também
uma API Key com escopo `write` (`Authorization: Bearer crm_…`). Assim os fluxos do n8n usam uma única
credencial (Bearer) para a captura e para o resto da API (`/conversations`, `/services`, `/calendar`,
`/followups`). A fonte continua sendo escolhida pelo `slug` e precisa existir e estar ativa. Chave
inválida, revogada ou só de leitura recebe a mesma resposta 401 de um token errado.

## ADR-048 — Assistente de campanhas com todos os objetivos de Página e Instagram
**Data:** 2026-12-03 · **Status:** aceito

O assistente passa de 4 para 9 objetivos: além de WhatsApp, cadastros, site e alcance, cria
seguidores na Página (`PAGE_LIKES`), impulsionamento de publicação já feita pelo CRM
(`POST_ENGAGEMENT` com `object_story_id`), Messenger, Direct do Instagram e visitas ao perfil.
Objetivos de uma rede só fixam a plataforma. Vendas/conversões, apps e vídeo **não** entram: exigem
pixel, catálogo ou app que a Integradata não usa hoje, e continuam no Gerenciador da Meta. Tudo segue
nascendo pausado e com rollback se a Meta recusar uma etapa.

## ADR-049 — Backup diário instalado pelo deploy e cópia externa por rclone
**Data:** 2026-12-03 · **Status:** aceito

Em vez de depender de alguém lembrar do `crontab -e`, o `remote-deploy.sh` instala de forma
idempotente o cron das 03:30 (desligável com `BACKUP_CRON=off`). A cópia para fora da VPS usa o
rclone, opcional por `BACKUP_RCLONE_REMOTE`, para não acoplar o CRM a um provedor (Drive, S3, B2...).

## ADR-050 — Documentação dentro do CRM em Markdown versionado
**Data:** 2026-12-03 · **Status:** aceito

A página **Documentação** (`/documentacao`) lê arquivos `.md` do próprio front
(`features/docs/content`), renderizados por um parser mínimo que escapa todo HTML. Sem CMS nem
dependência nova: a documentação muda no mesmo commit da funcionalidade e sai no mesmo deploy.

## ADR-051 — Catálogo de objetivos da Meta no modelo ODAX

**Contexto:** o assistente tinha uma lista plana de "objetivos". O dono quer criar pelo CRM tudo o
que o Gerenciador oferece (engajamento → vendas/leads) e, em breve, gerir tráfego de clientes.
**Decisão:** catálogo em `marketing/goals.py` com os 6 objetivos da Meta e, dentro de cada um, os
locais de conversão (`destination_type`), metas de desempenho e requisitos (Página, IG, pixel,
telefone, app, vídeo, post). O front monta os passos a partir de `GET /marketing/goals`; validações
ficam no backend. Catálogo de produtos (Advantage+ catálogo) e app com SDK ficam fora por exigirem
ativos que o CRM não gerencia.
**Consequência:** novos destinos entram editando uma tabela; as chaves antigas continuam válidas.

## ADR-052 — Conversions API pelo CRM com fila e hash

**Decisão:** eventos do funil (Lead, QualifiedLead, Purchase) vão para a Meta pela Conversions API
a partir do `emit_event`, gravados em `meta_capi_events` e enviados pelo worker (`send_capi`).
Somente dados em SHA-256; opt-out nunca sai; `event_id` determinístico evita duplicar.
**Por quê:** campanhas de Leads/Vendas otimizam melhor com o resultado real; a fila garante que uma
falha da Meta não quebra o CRM e permite repetir.

## ADR-053 — Públicos personalizados criados pelo CRM

**Decisão:** o CRM cria públicos de engajamento (Página, Instagram, site), lista de clientes (com
filtro por tag) e semelhantes, e guarda uma cópia em `meta_audiences` sincronizada com a conta.
**Por quê:** viabiliza o funil engajamento → remarketing → semelhante sem sair do CRM.

## ADR-054 — Vídeo nos anúncios via URL pública

**Decisão:** vídeos (MP4/MOV, até `MEDIA_VIDEO_MAX_MB`) ficam no volume de mídia e são enviados à
Meta por `file_url` (a Meta baixa da URL pública com token aleatório), esperando o processamento
antes de criar o anúncio. Publicações orgânicas continuam só com imagem.
**Por quê:** evita upload em partes pelo backend; o nginx precisa liberar 120 MB nessa rota.

## ADR-055 — Clientes de tráfego como contas de marketing, escopo por ContextVar

**Decisão:** `marketing_accounts` (casa + clientes opt-in, ligados a uma empresa). Cada conexão
Meta, mídia, publicação e evento de lead pertence a uma conta. A conta vem do header
`X-Marketing-Account` e fica num `ContextVar` (`use_account` no worker e no webhook), em vez de
um parâmetro em cada função.
**Por quê:** reaproveita todo o módulo de marketing sem duplicar telas nem services; a migração
cria a conta da casa e preenche os dados existentes, então nada muda para quem não usa clientes.

## ADR-056 — Leads do Lead Ads de clientes não entram no CRM

**Decisão:** leads de páginas de clientes ficam em `meta_lead_events.data` e saem pelo evento de
webhook `marketing.client_lead`; não viram contatos nem entram no funil da Integradata. CAPI e
lista de clientes continuam só da casa.
**Por quê:** o CRM é da Integradata; o lead pertence ao cliente, e o n8n entrega onde ele quiser.

## ADR-057 — Relatório do cliente por link público com token

**Decisão:** o mesmo HTML autocontido serve para o PDF (WeasyPrint) e para
`/marketing/report/{token}` (token aleatório de 32 caracteres, trocável e revogável, `noindex`,
só números da Meta da conta).
**Por quê:** o cliente acompanha sem login e sem acesso ao CRM; trocar o token corta o acesso.

## ADR-058 — Prévia do anúncio desenhada pelo CRM; a da Meta vira conferência opcional

**Decisão:** o assistente mostra uma prévia própria (`AdPreview.vue`: feed do Facebook e do
Instagram, Stories, Reels), montada na hora com os dados do formulário e as fotos da Página/IG
servidas pelo CRM (`GET /marketing/meta/avatar/{kind}`, cache de 6 h). A prévia oficial
(`generatepreviews`) continua na revisão: pedida em paralelo, com cache de 10 min por criativo, e
o back-end devolve só a URL do iframe do facebook.com (validada), com o link "Abrir no Facebook".
**Por quê:** o iframe da Meta carrega as imagens do fbcdn, que navegadores com proteção contra
rastreamento bloqueiam dentro de outro site; além disso cada prévia custa chamadas à Meta e
segundos de espera. A prévia local é instantânea e sempre carrega.

## ADR-059 — Assistente IA no CRM reaproveita as tools do MCP, com confirmação para gravar

**Decisão:** o chat (`modules/assistant`, página `/assistente`) chama o Claude pela Messages API
com as tools registradas em `app/mcp/tools.py`, executadas em processo como o usuário logado
(mesmo `Caller` do MCP). Tools de leitura rodam direto; as de escrita param o loop e só rodam
quando a pessoa aprova (`approve` com os ids). O histórico fica no navegador e volta inteiro a
cada envio; o servidor não guarda conversas. `pause_campaign`, `search_leads` e `import_leads`
ficam só para administradores.
**Por quê:** uma só implementação das ações (tela, MCP externo e assistente usam os mesmos
services e auditoria); a confirmação evita gravações erradas da IA; sem tabela de conversas não
há migração nem dados sensíveis guardados. O loop roda aqui (e não num agente hospedado) porque
as tools leem e gravam direto no banco do CRM.


## ADR-060 — Vendas da Kiwify e da Shopify entram por webhook assinado

**Decisão:** `modules/sales` recebe os webhooks públicos `/sales/webhook/kiwify` (assinatura
HMAC-SHA1 do corpo no parâmetro `signature`) e `/sales/webhook/shopify` (HMAC-SHA256 em
`X-Shopify-Hmac-Sha256`, conferindo também o domínio da loja). O segredo de cada plataforma é
colado na tela de Integrações e guardado com Fernet (`sales_channels`). Cada aviso vira um
`sales_orders` (único por plataforma + id do pedido): pago → contato cliente + oportunidade ganha
(o `opportunity.stage_changed` já enfileira o `Purchase` da Conversions API; com "Enviar a compra
para a Meta" desligado o evento é removido); reembolso → oportunidade perdida; carrinho abandonado
→ lead com tag. Os eventos `sale.paid`, `sale.refunded` e `sale.abandoned` saem pelos webhooks e
automações. Catálogo de produtos e construtor de páginas ficaram fora: as páginas continuam na
Kiwify/Shopify.
**Por quê:** webhooks não exigem app OAuth nem chamadas de saída, funcionam com qualquer produto
das duas plataformas e reaproveitam o fluxo já testado de oportunidade ganha → CAPI. Um pedido
pago nunca volta para pendente/abandonado, porque as plataformas não garantem a ordem dos avisos.

## ADR-061 — Posicionamentos por conjunto e cópia por rede

**Decisão:** a campanha mostra o investimento por rede (`/campaigns/{id}/platforms`, insights com
`breakdowns=publisher_platform`). Cada conjunto pode trocar os posicionamentos
(`PUT /adsets/{id}/placements`: lê o targeting atual na Meta e só troca `publisher_platforms` e as
`*_positions`; `null` = Advantage+) e pode ser copiado para uma rede só
(`POST /adsets/{id}/copy`: `/{adset}/copies` com `deep_copy`, status herdado, verba própria).
Destinos de uma rede só (Direct/Perfil do Instagram, Messenger, curtidas da Página) recusam a
troca com uma mensagem clara.
**Por quê:** marcar Facebook e Instagram não divide a verba; a Meta otimiza pelo menor custo e,
com orçamento pequeno, entrega quase tudo numa rede. Um conjunto separado por rede é a forma
suportada de garantir investimento em cada uma. Anúncios de mensagem com vários destinos
(`MESSAGING_INSTAGRAM_DIRECT_MESSENGER...`) exigem outro formato de criativo
(`asset_feed_spec`) e ficam para depois.

## ADR-062 — Arte vertical para Stories e botão nos anúncios de conversa

**Decisão:** o assistente aceita uma mídia vertical opcional (`vertical_media_id`). Com ela, o
criativo usa Placement Asset Customization: `asset_feed_spec` com duas mídias rotuladas
("feed" e "vertical") e duas `asset_customization_rules` (feeds do Facebook/Instagram e Stories
do Facebook/Instagram/Messenger). Anúncios de conversa (WhatsApp, Messenger, Direct) aceitam um
botão escolhido (`LEARN_MORE`, `SHOP_NOW`, `BOOK_NOW`, `GET_QUOTE`, `CONTACT_US`) mantendo o
`app_destination`. Se a Meta recusar o criativo, o CRM tenta de novo sem a vertical e com o
botão padrão, e devolve `warnings` que a tela mostra.
**Por quê:** a documentação da Meta só confirma a customização por posicionamento e esses botões
em objetivos antigos; para ODAX + WhatsApp não há garantia. Tentar e cair para o anúncio padrão
entrega o melhor resultado possível sem bloquear a criação. Reels ficam de fora até confirmar o
nome do posicionamento.

## ADR-063 — Remover a busca de leads e o follow-up; prospecção entra por planilha

**Decisão:** saem do CRM a busca de leads por IA (`modules/leads`, Google Places, tela Buscar
leads, tools MCP `search_leads`/`import_leads`) e as cadências de follow-up (`modules/followups`,
tela Follow-up, jobs `followups_due`/`followups_remarketing`, evento `followup.due`, fluxo 07 do
n8n). A migração 0015 apaga as tabelas `lead_*` e `followup_*` e tira `followup.due` dos destinos de
webhook (o downgrade recria as tabelas vazias). A prospecção é feita fora (buscador de CNPJ no
Colab) e entra por **Empresas › Importar** (CSV), sem tag e sem contato. Formato em
`docs/importar-empresas.md`, modelo em `docs/modelos/empresas.csv`.
**Por quê:** a Places API é paga e uma cópia local da base da Receita custaria disco e CPU na VPS;
o dono prefere tratar a planilha e escolher quem abordar. O follow-up automático saiu junto, por
decisão do dono. Exceção à regra de migração compatível: depois dela, a versão anterior do código
não encontra as tabelas (o rollback de código precisa do `alembic downgrade 0014`).
**Mantidos:** funil do WhatsApp (`modules/conversations`), catálogo, Google Agenda, captura e o
tipo de tarefa "follow-up". Mensagens antigas com `kind="followup"` continuam válidas.

## ADR-064 — Prospecção por nicho: tag na empresa, fila ritmada e IA no n8n

**Decisão:** novo módulo `prospecting`. Um **nicho** é uma tag + roteiro (dores, oferta, tom,
instruções). Criar o nicho cria a automação "Prospecção · <tag>" (gatilho novo
`company.tagged`, ação nova `prospect_whatsapp`). A tag numa empresa (tela, ação em massa ou
importação) põe a empresa numa **fila** (`prospect_items`); o job `prospect_dispatch` libera uma
por vez, com janela de horário, limite diário e intervalo sorteado, emitindo o webhook
`prospect.due`. O fluxo 09 do n8n confere o WhatsApp, a IA (Gemini) escreve a 1ª mensagem,
envia pela Evolution e confirma no CRM (`/sent`, `/skipped`, `/failed`, idempotentes). No envio
real o CRM cria o contato vinculado à empresa e a oportunidade em "Novo lead". O resumo do lead
(`/conversations/*`) ganhou `niche`, e o agente 02 continua a conversa com o roteiro.
**Modo teste:** tudo vai para o número do dono, sem janela, 1 por minuto, sem tocar no funil; o
agente usa o nicho do último teste quando o dono responde. A configuração nasce pausada e em
modo teste.
**Por quê:** um fluxo único com roteiros editáveis no CRM é mais simples que um fluxo por nicho
no n8n; a fila protege o número do WhatsApp de disparo em massa (marcar 300 empresas de uma vez
não envia 300 mensagens); a tela mostra o que saiu, o que foi pulado e por quê.
**Observações:** o evento leva a avaliação como texto (o HMAC conferido no n8n usa
`JSON.stringify`, que escreve `5.0` como `5`). O downgrade da migração 0016 apaga as automações
`company.tagged` e tira `prospect.due` dos destinos de webhook. O fluxo 08 continua para quem usa
"Contato criado" + tag Prospectar.

## ADR-065 — Estúdio de conteúdo: posts em lote com IA e artes desenhadas no CRM

**Contexto:** o dono quer movimentar muito os perfis da Integradata e dos clientes (ex.: Kelven),
sem depender de designer nem de outra ferramenta para cada post.
**Decisão:** módulo dentro de `marketing` (`studio.py`, `studio_router.py`, `cards.py`).
O perfil de marca (`marketing_content_profiles`, um por conta de marketing) guarda o briefing,
os pilares, as cores, os canais e os horários. "Gerar" chama o Claude (mesma chave e modelo do
Assistente) com uma ferramenta de saída estruturada e salva cada post como **rascunho** em
`social_posts`, com os textos das artes na coluna nova `studio`. As artes são desenhadas pelo
**Pillow** (1080×1350, fonte Inter empacotada em `marketing/fonts`, OFL), sem serviço externo
de imagem. Editar o texto redesenha a arte e apaga a antiga. "Agendar" distribui os rascunhos
escolhidos nos horários livres (fuso do negócio, gravado em UTC) e o worker `publish_posts`
publica como qualquer publicação agendada.
**Alternativas:** gerar imagens com IA (custo, texto ilegível nas imagens, risco de marca) e Canva
(depende de conta e aprovação manual). Ficam para depois, se precisar de fotos.
**Observações:** a IA é instruída a não inventar números, depoimentos nem resultados. Até 12
posts por leva (resposta cabe numa chamada). A migração 0017 é reversível (tira a tabela e a
coluna).
