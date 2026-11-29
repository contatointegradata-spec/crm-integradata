# Briefing original — CRM Integradata (uso interno e exclusivo)

> Documento de requisitos entregue pelo dono no início do projeto (2026-11-29).
> Resumo operacional em [`CLAUDE.md`](../CLAUDE.md); decisões em [`decisions.md`](decisions.md).

---

## 0. Como o agente deve trabalhar

- Engenheiro full-stack sênior construindo o **CRM da Integradata**, empresa de desenvolvimento de software, automação, dados e growth marketing tech, de Patos de Minas - MG.
- O CRM é de **uso exclusivo da Integradata** (single-tenant, sem multiempresa, sem cadastro público). Não construir billing, planos nem onboarding de clientes.
- Trabalhar em **fases** (seção 9). Ao fim de cada fase: rodar lint + testes + build, atualizar o README, fazer commit e dizer o que ficou pronto e o que falta. **Não pular para a fase seguinte sem a anterior funcionando.**
- Commits pequenos no padrão **Conventional Commits** (`feat:`, `fix:`, `chore:`, `docs:`, `refactor:`, `test:`), de forma consistente.
- Quando houver ambiguidade, **escolher a opção mais simples e documentar a decisão** em `docs/decisions.md` (ADR curto). Só perguntar se for algo irreversível ou que mude o escopo.
- Nunca colocar segredos no código. Tudo via variáveis de ambiente, com `.env.example` completo e comentado.
- Toda a interface e mensagens ao usuário em **português do Brasil**. Código, nomes de variáveis e commits podem ser em inglês.

## 1. Contexto do dono

- Desenvolvedor com **JavaScript e Python**; no front prefere **Vue.js**. Ainda não domina TypeScript, Java nem Spring Boot.
- Já opera uma **VPS na Hostinger** com **n8n**, **Evolution API** (WhatsApp) e outros projetos em Docker.
- Portanto: stack em **Vue 3 + Python**, código bem comentado nos pontos não óbvios, fácil de subir em Docker na VPS.

## 2. Stack

| Camada | Escolha |
|---|---|
| Front-end | **Vue 3** (Composition API, `<script setup>`), **Vite**, **Vue Router**, **Pinia**, **TanStack Query (vue-query)** |
| UI | **Tailwind CSS** + componentes próprios/`shadcn-vue` (Radix Vue), ícones **lucide-vue-next**, animações com **@formkit/auto-animate** e transições nativas do Vue; kanban com **vuedraggable** (ou `@vueuse/integrations` + SortableJS) |
| Back-end | **Python 3.12 + FastAPI**, **SQLAlchemy 2.x (async)**, **Alembic**, **Pydantic v2** |
| Banco | **PostgreSQL 16** (extensões `pg_trgm` para busca textual e `pgvector` reservado para uso futuro com IA) |
| Cache/filas | **Redis** + **ARQ** (ou Celery) para jobs em background |
| Auth | Login único com e-mail/senha (hash **argon2**), sessão por **cookie httpOnly** + CSRF; suporte a **API Keys** para n8n/MCP |
| MCP | **MCP Python SDK (FastMCP)**, transporte **streamable HTTP**, montado no mesmo backend em `/mcp` |
| IA | **Anthropic API (Claude)** atrás de uma interface `LLMProvider` |
| Infra | **Docker Compose** (api, web, worker, postgres, redis), **Caddy** ou **Traefik** como proxy com HTTPS na VPS |
| Qualidade | Backend: `ruff`, `mypy`, `pytest`. Front: `eslint`, `prettier`, `vitest`, Playwright no fluxo crítico. **GitHub Actions** em PR/push |

## 3. Identidade visual e UX (estilo GoHighLevel, versão clara e leve)

**Princípios:** fundo branco, tipografia fina, muito respiro, interface viva e responsiva. Deve parecer um produto SaaS premium, não um painel administrativo genérico.

- **Fundo:** branco puro (`#FFFFFF`) nas áreas de trabalho; superfícies secundárias em `#FAFAFB`; bordas `1px` em `#EDEEF1`. Sem sombras pesadas (no máximo sombra suave em popovers e modais).
- **Tipografia:** **Inter** (ou *Plus Jakarta Sans*) com pesos **300 (corpo)**, **400 (rótulos)**, **500 (títulos pequenos)**. Evitar negrito pesado. Títulos de página em 300/400, tamanho generoso, `letter-spacing` levemente negativo. Números de métricas em peso 300 e tamanho grande.
- **Cor de marca:** destaque configurável por variável CSS (sugestão inicial: `#4F46E5` ou o azul da Integradata). Usar com moderação: botão primário, item ativo, links, foco. Status com cores suaves (fundo pastel + texto escuro).
- **Tokens:** tudo em variáveis CSS (`--color-*`, `--radius-*`, `--space-*`) e no `tailwind.config`. Preparar o modo escuro, mas **entregar só o claro**.
- **Layout:** sidebar esquerda fina e recolhível (ícones + rótulo, tooltip quando recolhida), topbar com busca global, seletor de pipeline e atalhos; conteúdo em largura fluida.
- **Interação:**
  - **Paleta de comandos `Ctrl/Cmd + K`**: buscar contato/empresa/contrato, criar registro, navegar, executar ações.
  - **Kanban com drag & drop** fluido (animação, otimista, com rollback em erro).
  - **Edição inline** em tabelas e campos de detalhe (Enter salva, Esc cancela).
  - **Painéis laterais (slide-over)** para ver/editar registro sem perder o contexto.
  - **Tabelas** com colunas configuráveis, ordenação, filtros salvos ("visões"), seleção em massa, paginação por cursor/infinite scroll, virtualização acima de ~200 linhas.
  - **Skeleton loaders**, estados vazios com CTA, toasts discretos, confirmações para ações destrutivas, **desfazer (undo)** em exclusões simples.
  - **Atalhos de teclado** (`G` depois `C` para contatos, `N` novo, `/` busca, etc.) com folha de ajuda em `?`.
  - Transições curtas (120–200 ms). Respeitar `prefers-reduced-motion`.
- **Responsivo** (desktop primeiro, usável no celular) e **acessível** (foco visível, contraste AA, teclado, `aria-*`).

## 4. Módulos e modelo de dados

UUIDs, `created_at/updated_at`, **soft delete** (`deleted_at`) nas entidades principais e **auditoria** (quem/quando/o quê).

### 4.1 Contatos & Empresas
- **Contact**: nome, e-mails (múltiplos), telefones (múltiplos, com flag WhatsApp), cargo, empresa (FK), cidade/UF, origem, responsável, tags, **status de relacionamento** (lead, prospect, cliente, ex-cliente, parceiro), consentimento/LGPD (base legal, opt-in/out, data), campos personalizados.
- **Company**: razão social, nome fantasia, CNPJ (validação), site, Instagram, segmento/nicho, porte, endereço, cidade/UF, coordenadas, `google_place_id`, rating/reviews, campos personalizados.
- **Custom fields** (texto, número, data, seleção, multisseleção, boolean, URL, moeda) para contato, empresa, oportunidade e contrato.
- **Tags** e **Listas/Segmentos** (estáticos e dinâmicos).
- **Deduplicação** por e-mail/telefone/CNPJ/similaridade de nome (`pg_trgm`), tela de **mesclar duplicados**.
- **Importar/Exportar CSV** com mapeamento de colunas e pré-visualização de erros.
- **Timeline unificada** por contato/empresa.

### 4.2 Pipeline / Oportunidades
- **Pipeline** com **etapas configuráveis** (nome, cor, probabilidade, tipo: aberta/ganha/perdida). Múltiplos pipelines. Iniciais: *Prospecção (outbound)* e *Projetos/Vendas*.
- **Opportunity**: título, contato, empresa, valor (único e/ou MRR), BRL, etapa, responsável, previsão de fechamento, origem, motivo de perda, produtos/serviços, campos personalizados, histórico de etapas.
- Visões: **Kanban**, **Lista** e **Previsão** (forecast ponderado).
- Regras: "Ganha" → oferecer **gerar contrato**; "Perdida" → exigir motivo.

### 4.3 Contratos
- **ContractTemplate**: rich-text (TipTap) com **variáveis** (`{{cliente.nome}}`, `{{empresa.cnpj}}`, `{{valor}}`, `{{vigencia_inicio}}`...), cláusulas reutilizáveis.
- **Contract**: número sequencial (`INT-2026-0001`), cliente/empresa, oportunidade, template, **tipo** (projeto fechado, recorrência, consultoria, manutenção), valor, forma de pagamento, **vigência**, **renovação automática**, **reajuste**, anexos, **status** (rascunho → enviado → assinado → ativo → em renovação → encerrado/cancelado), versões e histórico.
- **PDF** (WeasyPrint ou similar). Assinatura eletrônica futura (`SignatureProvider`: Autentique, ClickSign, D4Sign).
- **Alertas** de vencimento/renovação/reajuste (30/15/7 dias) virando tarefas e notificações.
- **Parcelas/Cobranças simples** com status e visão de **MRR** e **receita prevista**. Sem emissão fiscal nem gateway.

### 4.4 Atividades & Tarefas
- Tarefas com responsável, prazo, prioridade, vínculo, recorrência.
- Notas, ligações, reuniões e e-mails manuais.
- Visão **"Hoje"** como tela inicial do dia.

### 4.5 Captura automática de leads
- **Webhooks de entrada** (`POST /api/v1/capture/webhook/{source}`) com token por fonte, validação, mapeamento configurável e **idempotência**. Para n8n, site, Meta Lead Ads, Evolution API, Typeform...
- **Formulários embutíveis** (script/iframe, honeypot, redirecionamento, evento de conversão).
- **Regras na entrada**: deduplicar, tags, responsável (round-robin/fixo), criar oportunidade, tarefa de primeiro contato, webhook de saída.
- **Log de capturas** com **reprocessar**. Rastreio de UTM/referrer/campanha.

### 4.6 Automações simples
- Gatilho → condições → ações (formulário, sem canvas). Gatilhos: contato criado, etapa alterada, tag adicionada, contrato próximo de vencer, tarefa atrasada. Ações: criar tarefa, mudar etapa, adicionar tag, **chamar webhook (n8n)**, atribuir responsável, notificar.
- Fluxos complexos ficam no **n8n**.

### 4.7 Dashboard e Relatórios
- Leads novos, conversão por etapa, valor em pipeline, forecast, MRR, contratos a vencer, receita prevista x realizada, origem, desempenho por responsável, tempo médio por etapa. Filtros e exportar CSV.

### 4.8 Configurações
- Perfil e senha, **API Keys** (escopos, último uso), **Webhooks de saída** (HMAC, backoff), pipelines/etapas, custom fields, tags, templates de contrato, usuários (1 admin, modelo pronto para mais), **Integrações**, **Log de auditoria**.

## 5. Integrações — estrutura agora, conexão real "em andamento"

Construir arquitetura e telas; conectores não funcionais aparecem como **"Em breve / Em andamento"**. Cada integração atrás de interface/adaptador.

- **5.1 n8n (prioridade alta)**: entrada (webhooks de captura + REST com API Key); saída (eventos `contact.created`, `opportunity.stage_changed`, `contract.signed`, `contract.expiring`, `task.overdue`... com HMAC e retentativas). Exemplos importáveis em `docs/integrations.md`.
- **5.2 Google**: OAuth2 com tokens criptografados; adaptadores Calendar, Gmail, Sheets, Places. Tela "Conectar conta Google" e adaptadores com `NotImplemented` + testes de contrato.
- **5.3 WhatsApp**: adaptador para **Evolution API** (receber via webhook para a timeline e enviar). Estrutura pronta; ativar depois.

## 6. Busca inteligente de leads por IA — estrutura agora

Exemplo: *"Traga contatos em Patos de Minas no nicho de estética que não têm site no Google."*

1. **Interpretação (LLM → JSON)**: `{ nicho, cidade, uf, raio_km, filtros: { sem_site, min_reviews, min_rating, tem_telefone, tem_instagram }, limite }`, validado com Pydantic; perguntar de volta se faltar algo.
2. **Descoberta**: `PlacesProvider` com **Google Places API (New)** (Text/Nearby Search), paginação, field mask enxuto, controle de custo (limite, cache por `placeId`, orçamento mensal).
3. **Enriquecimento e filtro**: sem site próprio (vazio ou só rede social/diretório), telefone E.164 (celular/WhatsApp), Instagram por heurística, dedupe contra a base, marcar "já é meu contato".
4. **Qualificação (LLM opcional)**: score 0–100 com justificativa e sugestão de primeira mensagem.

**UX:** tela "Buscar leads" com prompt grande, chips editáveis, resultados com checkbox, **"Importar selecionados"** (Empresa + Contato + tag `origem:busca-ia` + oportunidade opcional), histórico de buscas.

**Regras:** respeitar termos de uso; **sem scraping** proibido; registrar origem e base legal (LGPD – legítimo interesse) e opt-out; **nunca envio em massa automático**.

## 7. MCP — estrutura agora, expansão "em andamento"

Servidor MCP em `/mcp` (streamable HTTP), API Key Bearer.
- **Tools:** `search_contacts`, `get_contact`, `create_contact`, `update_contact`, `add_note`, `create_task`, `list_pipelines`, `list_opportunities`, `create_opportunity`, `move_opportunity_stage`, `list_contracts`, `get_contract`, `search_leads`, `import_leads`.
- **Resources:** `crm://pipelines`, `crm://contact/{id}`, `crm://contract/{id}`, `crm://dashboard/summary`.
- **Prompts:** "Resumir conta", "Preparar follow-up", "Revisar pipeline da semana".
- **Segurança:** escopos (leitura/escrita/admin), destrutivas desabilitadas por padrão e com confirmação, log de chamadas, rate limit.
- Documentar em `docs/mcp.md` (Claude Desktop / Claude Code / MCP Inspector).

## 8. Requisitos não funcionais

- **Segurança:** argon2, cookies `Secure/HttpOnly/SameSite`, CSRF, CORS restrito, rate limiting (login, webhooks, MCP), validação, proteção SSRF em webhooks de saída, criptografia de tokens de terceiros (Fernet/KMS), headers de segurança, auditoria.
- **LGPD:** base legal e consentimento, exportar e **apagar dados de um titular**, retenção configurável.
- **Observabilidade:** logs JSON, `request_id`, `/healthz` e `/readyz`, Sentry opcional.
- **Performance:** índices (inclusive `pg_trgm`), paginação por cursor, sem N+1, jobs pesados fora do request.
- **Backup:** `infra/backup.sh` (pg_dump + rotação) e instruções de restauração.
- **API:** REST em `/api/v1`, OpenAPI em `/docs`, erros `{code, message, details}`, idempotência na captura.
- **Testes:** domínio e endpoints críticos (auth, captura, pipeline, contratos, MCP); seeds (`make seed`) em pt-BR.

## 9. Plano de entrega por fases

- **Fase 0 — Fundação:** monorepo, Docker Compose, `.env.example`, Makefile, CI, README, design tokens e layout base (sidebar, topbar, `Ctrl+K`), login, `/healthz`. *Pronto quando:* `docker compose up` sobe tudo, login funciona, CI verde.
- **Fase 1 — Núcleo CRM:** contatos, empresas, tags, campos personalizados, timeline, notas, tarefas, "Hoje", CSV, deduplicação, busca global. *Pronto quando:* cadastrar, importar, buscar, editar inline e ver a timeline.
- **Fase 2 — Pipeline e Contratos:** pipelines/etapas, kanban, oportunidades, forecast, templates, contrato a partir de oportunidade ganha, PDF, status, alertas, parcelas e MRR. *Pronto quando:* ganhar uma oportunidade, gerar o contrato em PDF e ver o MRR no dashboard.
- **Fase 3 — Captura e Integrações base:** webhooks de entrada/saída, formulários, regras, log de capturas, API Keys, automações, **n8n funcional**, telas de integrações, dashboard completo. *Pronto quando:* um fluxo do n8n cria um lead no CRM e outro é disparado ao mudar de etapa.
- **Fase 4 — MCP e Busca de leads com IA.** *Pronto quando:* pedir via Claude (MCP) ou na tela "clínicas de estética em Patos de Minas sem site" e importar os resultados.
- **Fase 5 — Endurecimento e deploy:** E2E, revisão de segurança, backup, deploy na VPS com HTTPS, `docs/deploy.md`, polimento visual e de acessibilidade.

## 10. Git, GitHub e uso diário

- `main` protegida por convenção; branches `feat/<assunto>` com PR (para o CI validar).
- `.gitignore` completo, `LICENSE` **proprietária**, repositório **privado**.
- `ci.yml`: lint + testes (api e web) + build das imagens.
- README: visão geral, pré-requisitos, como rodar, variáveis, `make create-admin`, MCP, deploy.

## 11. Definição de pronto (cada fase)

- Funciona de ponta a ponta no Docker Compose limpo.
- Lint, tipos e testes passando; CI verde.
- Migrações Alembic versionadas e reversíveis.
- UI fiel à seção 3, sem regressões de acessibilidade básica.
- Documentação atualizada (README + `docs/`).
- Resumo final: o que foi feito, decisões, pendências e próximo passo.
