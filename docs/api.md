# API — convenções

- Base: `/api/v1`. Documentação interativa (OpenAPI/Swagger) em **`/docs`**; esquema em `/openapi.json`.
- JSON em UTF-8. Datas em ISO 8601 com fuso (UTC no banco).
- IDs são UUID.

## Autenticação

| Cliente | Como autentica |
|---|---|
| Front-end (navegador) | Cookie de sessão `crm_session` (httpOnly) + header `X-CSRF-Token` em métodos que alteram dados |
| n8n, scripts, MCP | `Authorization: Bearer crm_...` (API Key; sem CSRF; chave só leitura não altera dados) |
| Webhook de captura | `X-Capture-Token: cap_...` (token da fonte) |

### Endpoints (Fase 0)

| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/api/v1/auth/login` | `{email, password}` → `{user, csrf_token}` e define o cookie |
| `GET` | `/api/v1/auth/me` | Usuário logado + `csrf_token` (401 se não houver sessão) |
| `POST` | `/api/v1/auth/logout` | Revoga a sessão (exige `X-CSRF-Token`) → 204 |
| `GET` | `/healthz` | Liveness: o processo está de pé |
| `GET` | `/readyz` | Readiness: banco e Redis respondendo (503 se não) |

Exemplo com `curl`:

```bash
curl -c cookies.txt -X POST http://localhost:8080/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@integradata.local","password":"admin-dev-12345"}'
# → {"user": {...}, "csrf_token": "abc..."}

curl -b cookies.txt -X POST http://localhost:8080/api/v1/auth/logout -H 'X-CSRF-Token: abc...'
```

### Endpoints (Fase 1 — núcleo do CRM)

Todos exigem sessão (cookie) e, em escrita, `X-CSRF-Token`. Lista completa com os campos
em `/docs`.

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/contacts` | Lista paginada. Filtros: `q`, `status` (repetível), `tag_id` (repetível), `owner_id`, `company_id`, `city`, `state`, `source`; `sort` = `name`, `-created_at` (padrão), `updated_at`, `last_activity_at` (com `-` = decrescente) |
| `POST` | `/contacts` | Cria. Duplicado (mesmo e-mail/telefone) → 409 `duplicate_contact` com `details.matches`; `?allow_duplicate=true` cria mesmo assim. `company_name` vincula/cria empresa pelo nome |
| `GET/PATCH/DELETE` | `/contacts/{id}` | Detalhe, edição parcial, exclusão lógica (lixeira) |
| `POST` | `/contacts/{id}/restore` | Desfaz a exclusão |
| `GET` | `/contacts/{id}/timeline` | Timeline (paginada por cursor, mais recente primeiro) |
| `POST` | `/contacts/bulk` | `{ids, action}` com `action` = `delete`, `restore`, `add_tags`, `remove_tags`, `set_owner`, `set_status` |
| `GET` | `/contacts/export.csv` | CSV (`;`, UTF-8 com BOM) com os mesmos filtros da lista |
| `GET` | `/duplicates/contacts` | Grupos de possíveis duplicados com o motivo (`email`, `phone`, `name`) |
| `POST` | `/contacts/merge` | `{target_id, source_ids}`: mescla tudo no `target` |
| — | `/companies...` | Mesmas rotas de contatos (`/companies`, `/{id}`, `/restore`, `/timeline`, `/bulk`, `/export.csv`, `/merge`, `/duplicates/companies`). CNPJ duplicado → 409 `duplicate_cnpj` |
| `POST/PATCH/DELETE` | `/activities[/{id}]` | Nota, ligação, reunião, e-mail ou WhatsApp na timeline (`kind`, `body`, `contact_id`/`company_id`) |
| `GET` | `/tasks` | Filtros: `status` (`open` padrão, `done`, `canceled`), `due` (`overdue`, `today`, `today_or_overdue`, `week`, `upcoming`, `no_date`), `contact_id`, `company_id`, `assignee_id`, `kind` |
| `POST/PATCH/DELETE` | `/tasks[/{id}]` | Criar, editar, excluir (lixeira). `due_date` + `due_time` opcional, no fuso `APP_TIMEZONE` |
| `POST` | `/tasks/{id}/complete` · `/reopen` · `/restore` | Concluir (gera a próxima se for recorrente e registra na timeline), reabrir, desfazer exclusão |
| `GET` | `/today` | Números do dia, agenda (hoje + atrasadas) e contatos recentes |
| `GET` | `/search?q=` | Busca global: contatos, empresas e tarefas (sem acento; aceita erro de digitação no Postgres) |
| `GET/POST/PATCH/DELETE` | `/tags[/{id}]` | Tags (a listagem traz o uso) |
| `GET/POST/PATCH/DELETE` | `/custom-fields[/{id}]` | Campos personalizados (`?entity=contact`) |
| `POST` | `/imports/{contacts|companies}` | Importação: `{rows, dry_run, on_duplicate, tags, status}` → relatório por linha |
| `GET` | `/users` | Usuários ativos (para "responsável") |

### Endpoints (Fase 2 — pipeline e contratos)

| Método | Rota | Descrição |
|---|---|---|
| `GET/POST` | `/pipelines` | Pipelines com etapas (os dois padrão nascem no primeiro acesso) |
| `PATCH/DELETE` | `/pipelines/{id}` | Renomear, arquivar (`is_archived`), excluir (só vazio → 409 `pipeline_in_use`) |
| `POST` · `PUT` | `/pipelines/{id}/stages` · `/pipelines/{id}/stage-order` | Nova etapa · reordenar (`{stage_ids}`) |
| `PATCH/DELETE` | `/stages/{id}` | Editar etapa; excluir com oportunidades exige `?move_to=<etapa>` (senão 409 `stage_in_use`) |
| `GET/POST` | `/opportunities` | Lista (filtros `pipeline_id`, `stage_id`, `status`, `owner_id`, `contact_id`, `company_id`, `q`; `sort=position` = ordem do kanban) |
| `GET/PATCH/DELETE` | `/opportunities/{id}` | O PATCH aceita `stage_id` (+ `lost_reason`) e devolve `{opportunity, suggest_contract}` |
| `POST` | `/opportunities/{id}/move` | `{stage_id, before_id?, lost_reason?}` (kanban). Etapa perdida sem motivo → 422 `lost_reason_required` |
| `GET` | `/opportunities/forecast?pipeline_id=` | Totais, ponderado por probabilidade, por mês e por etapa |
| `GET` | `/opportunities/{id}/timeline` · `/opportunities/export.csv` | Timeline · CSV |
| `GET` | `/contract-variables` | Variáveis disponíveis nos templates |
| `GET/POST/PATCH/DELETE` | `/contract-templates[/{id}]` · `/contract-clauses[/{id}]` | Templates (HTML sanitizado) e cláusulas |
| `POST` | `/contract-templates/starter` | Cria o modelo inicial de prestação de serviços |
| `GET/POST` | `/contracts` | Lista (`q`, `status`, `contract_type`, `contact_id`, `company_id`, `opportunity_id`, `expiring_days`) · criar (`template_id`, `opportunity_id` preenchem o resto) |
| `GET/PATCH/DELETE` | `/contracts/{id}` | Texto (`body_html`) só editável em rascunho/enviado (409 `contract_locked`); excluir só rascunho/cancelado |
| `POST` | `/contracts/{id}/status` | `{status, reason?}`; transição inválida → 409 `invalid_transition`; cancelar exige `reason` |
| `POST` | `/contracts/{id}/render` | Refaz o texto pelo template com os dados atuais |
| `GET` | `/contracts/{id}/pdf` · `/versions` · `/timeline` | PDF (`?download=false` abre no navegador) · versões · histórico |
| `POST` | `/contracts/{id}/installments/generate` · `/contracts/{id}/installments` | Gerar parcelas (`?replace=true` refaz) · adicionar uma |
| `PATCH/DELETE` | `/installments/{id}` | `{status: "paid"}` marca pago hoje pelo valor da parcela |
| `POST` | `/contracts/alerts/run` | (admin) roda agora a rotina diária de alertas |
| `GET` | `/dashboard/summary` | MRR, ARR, contratos a vencer, parcelas atrasadas, pipeline e receita por mês |

Valores em dinheiro vão e voltam como **string decimal** (`"1500.00"`), nunca float.

Exemplo: criar um contato com `curl` (depois do login acima):

```bash
curl -b cookies.txt -X POST http://localhost:8080/api/v1/contacts \
  -H 'Content-Type: application/json' -H 'X-CSRF-Token: abc...' \
  -d '{"name":"Ana Souza","emails":[{"email":"ana@exemplo.com"}],
       "phones":[{"phone":"(34) 99999-0000","is_whatsapp":true}],"company_name":"Clínica Bella"}'
```

Telefones são gravados em E.164 (`+5534999990000`), CNPJ só com dígitos/letras (aceita o
formato alfanumérico de 2026), e-mails em minúsculas, Instagram sem `@`.

## Erros

Toda falha tem o mesmo formato:

```json
{ "code": "invalid_credentials", "message": "E-mail ou senha incorretos.", "details": null }
```

| HTTP | `code` (exemplos) |
|---|---|
| 401 | `not_authenticated`, `invalid_credentials` |
| 403 | `csrf_failed`, `forbidden` |
| 404 | `not_found` |
| 400 | `invalid_cursor` |
| 409 | `email_taken`, `duplicate_contact`, `duplicate_cnpj`, `tag_exists`, `key_taken`, `stage_in_use`, `pipeline_in_use`, `invalid_transition`, `contract_locked`, `installments_exist` |
| 422 | `validation_error` (em `details` vai a lista de campos), `invalid_custom_fields` (em `details`: `{chave: mensagem}`), `weak_password` |
| 429 | `rate_limited` (com header `Retry-After`) |
| 500 | `internal_error` |

`message` é sempre em português e pode ser mostrada ao usuário; `code` é estável para o código tratar.

## Rastreio

Toda resposta tem `X-Request-ID`. Se o cliente mandar um, ele é reaproveitado. O mesmo ID
aparece nos logs JSON da API, facilitando a investigação de erros.

## Paginação, filtros e ordenação

- Paginação por cursor: `?limit=50&cursor=<opaco>` → `{ items, next_cursor }`
  (`next_cursor` nulo = acabou). Não monte o cursor à mão; use o que a API devolveu.
- Filtros por query string; listas repetem a chave (`?status=lead&status=customer`).
- Ordenação com `?sort=campo` (crescente) ou `?sort=-campo` (decrescente).

## Próximas convenções (Fase 3)

- `Idempotency-Key` nos endpoints de captura.

### Endpoints (Fase 3 — captura e integrações)

Detalhes de uso com o n8n em [integrations.md](integrations.md).

| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/capture/webhook/{slug}` | **Público** (token da fonte em `X-Capture-Token`). Cria/atualiza contato, oportunidade e tarefa. `Idempotency-Key` ou `external_id` evitam duplicar. Rate limit por fonte+IP |
| `GET/POST` | `/capture/sources` | Fontes de captura · criar (devolve o `token` uma vez) |
| `PATCH/DELETE` | `/capture/sources/{id}` | Regras (tags, status, responsável, oportunidade, tarefa, ativa) · excluir |
| `POST` | `/capture/sources/{id}/rotate-token` | Gera um token novo (o anterior para de funcionar) |
| `GET` | `/capture/events` | Log de capturas (cursor; filtros `source_id`, `status` = `created`/`updated`/`error`) |
| `POST` | `/capture/events/{id}/reprocess` | Reprocessa uma captura com erro (409 se já processada) |
| `GET/POST` | `/api-keys` · `DELETE /api-keys/{id}` | Listar · criar (`{name, scopes}`; a chave aparece uma vez) · revogar. Só sessão de admin |
| `GET` | `/webhooks/events` | Eventos disponíveis |
| `GET/POST/PATCH/DELETE` | `/webhooks[/{id}]` | Webhooks de saída (`rotate_secret` no PATCH gera novo segredo). Só sessão de admin |
| `POST` | `/webhooks/{id}/test` | Envia um evento `ping` agora e devolve o resultado |
| `GET` | `/webhooks/{id}/deliveries` | Últimas entregas (status, tentativas, HTTP, erro) |
| `POST` | `/webhooks/deliveries/{id}/retry` | Reenvia agora |
| `GET` | `/forms/public/{slug}` · `/forms/public/{slug}/embed.js` | **Públicos.** Página do formulário (pode ir em iframe) e script de embed |
| `POST` | `/forms/public/{slug}/submit` | **Público.** Envio (`_id` dá idempotência; campo isca `website`; rate limit por IP) |
| `GET/POST/PATCH/DELETE` | `/forms[/{id}]` | Formulários (campos, textos, fonte de captura, cor, ativo). Escrita só admin |
| `GET` | `/automations/triggers` | Gatilhos e campos disponíveis para condições |
| `GET/POST/PATCH/DELETE` | `/automations[/{id}]` | Automações (`trigger`, `conditions`, `actions`, `is_active`). Escrita só admin |
| `GET` | `/automations/runs` | Últimas execuções (`automation_id` opcional) |
| `GET` | `/dashboard/reports` | Relatórios: `date_from`, `date_to`, `pipeline_id` → origem, funil, tempo por etapa, responsáveis |
| `GET` | `/audit` | Log de auditoria (cursor; `action` por prefixo, `entity_type`, `entity_id`, `actor_id`, `date_from`, `date_to`). Só admin |
| `POST` | `/auth/password` | Troca a própria senha (`current_password`, `new_password` ≥ 10) e encerra as outras sessões |

### Endpoints (Marketing — Meta)

Guia completo em [meta.md](meta.md). Escrita de campanhas (criar, ativar/pausar, orçamento) e
conexão: só sessão de **admin**.

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/marketing/meta/connection` | Estado da conexão (permissões, conta, Página, Instagram, URL e token do webhook para admin) |
| `POST` | `/marketing/meta/connect` | `{access_token, app_secret}` do System User → valida e devolve contas e Páginas |
| `GET` · `PUT` | `/marketing/meta/options` · `/marketing/meta/assets` | Listar · escolher `{ad_account_id, page_id}` (inscreve o webhook `leadgen`) |
| `DELETE` | `/marketing/meta/connection` | Desconectar (apaga o token) |
| `POST` | `/marketing/meta/sync?days=7` | Sincronizar agora (campanhas, conjuntos, anúncios, métricas) |
| `GET` | `/marketing/summary?date_from&date_to` | Painel: métricas da Meta + atribuição pelo CRM (CPL, CAC, ROAS) |
| `GET/POST` | `/marketing/meta/webhook` | **Público.** Verificação (`hub.challenge`) e eventos `leadgen` (assinatura `X-Hub-Signature-256`) |
| `GET` | `/marketing/campaigns` · `/marketing/campaigns/{id}` | Lista (com números de N dias) · detalhe com conjuntos e anúncios |
| `POST` | `/marketing/campaigns` | Assistente: cria campanha+conjunto+criativo+anúncio **pausados** |
| `POST` | `/marketing/campaigns/preview` | Prévia oficial (feed do Facebook e do Instagram) |
| `POST` | `/marketing/campaigns/{id}/status` | `{status: ACTIVE|PAUSED}` |
| `PATCH` | `/marketing/adsets/{id}/budget` | `{daily_budget}` em reais |
| `GET` | `/marketing/geo?q=` · `/marketing/lead-forms` | Buscar cidades · formulários de Lead Ads da Página |
| `POST` | `/marketing/media` | Upload de imagem (corpo = bytes, `Content-Type: image/*`, `X-Filename`) → JPEG |
| `GET` | `/media/{token}.jpg` | **Público.** Imagem para a Meta baixar |
| `GET/POST/PATCH/DELETE` | `/marketing/posts[/{id}]` | Publicações (`action`: `draft`, `schedule` com `scheduled_at`, `publish`) |
| `POST` | `/marketing/posts/{id}/metrics` | Atualizar métricas do post (FB e IG) |
