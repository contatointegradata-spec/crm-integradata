# Integrações

Cada integração fica em `apps/api/app/integrations/<nome>/`, atrás de uma interface própria
(adaptador). Ligar ou trocar um fornecedor não exige mexer no resto do sistema.

| Integração | Situação | Fase |
|---|---|---|
| **n8n**: webhooks de entrada (captura de leads) | **Pronto** | 3 |
| **n8n**: webhooks de saída (eventos do CRM, HMAC + retentativas) | **Pronto** | 3 |
| **API Keys** para n8n/scripts/MCP | **Pronto** | 3 |
| **Google OAuth2** (tokens criptografados com Fernet) | Estrutura na 3, conexão real depois | 3+ |
| Google Calendar / Gmail / Sheets | Adaptadores com `NotImplemented` + testes de contrato | 3+ |
| **Google Places API (New)**: busca de leads | Em andamento | 4 |
| **WhatsApp** via Evolution API (instância já existe na VPS) | Estrutura na 3, ativação depois | 3+ |
| **Anthropic (Claude)** via interface `LLMProvider` | Em andamento | 4 |
| Assinatura eletrônica (`SignatureProvider`: Autentique, ClickSign, D4Sign) | Futuro | — |

## Como os leads chegam ao CRM

```
Site (gestao.integradata.app.br) ──POST──► n8n "05 - Lead do Site"
                                             ├─► planilha, WhatsApp de confirmação, e-mail
                                             └─► CRM  POST /api/v1/capture/webhook/site
                                                   → contato (sem duplicar) + oportunidade
                                                     "Novo lead" + tarefa de primeiro contato
n8n "01 - Prospecção" ─────────────────────────► CRM  POST /api/v1/capture/webhook/prospeccao

CRM (lead capturado, contato/oportunidade criados, mudança de etapa)
   ──POST assinado (HMAC)──► n8n "06 - Eventos do CRM"
```

## Entrada: captura de leads

1. No CRM, **Captura → Nova fonte** (ex.: nome "Site", identificador `site`). Defina as regras:
   tags, status do contato, responsável, se cria oportunidade (pipeline/etapa) e tarefa.
2. Copie a **URL** e o **token** (o token aparece uma vez; se perder, gere outro).
3. No n8n, crie uma credencial **Header Auth** com nome do header `X-Capture-Token` e o token
   como valor, e use um nó **HTTP Request**:

| Campo | Valor |
|---|---|
| Method | `POST` |
| URL | `https://crm.integradata.app.br/api/v1/capture/webhook/site` |
| Authentication | Generic → Header Auth (a credencial acima) |
| Header opcional | `Idempotency-Key: {{ $execution.id }}` (reenvio não duplica) |
| Body (JSON) | `{ "name": ..., "whatsapp": ..., "email": ..., "business_type": ..., "message": ..., "page": ... }` |
| On Error | *Continue* (se o CRM estiver fora, o resto do fluxo segue) |

Campos aceitos (o primeiro preenchido vence): `name`/`nome`, `email`, `phone`/`whatsapp`/`telefone`/
`celular`, `company`/`empresa`, `business_type`/`businessType`/`tipoNegocio`/`segmento`,
`message`/`mensagem`, `city`/`cidade`, `state`/`uf`, `utm_source`, `utm_medium`, `utm_campaign`,
`utm_term`, `utm_content`, `page`/`pagina`, `referrer`, `external_id`. É obrigatório o nome e um
e-mail ou telefone. Também aceita o item inteiro do Webhook do n8n (`{"body": {...}}`).

Resposta: `201 {"ok": true, "status": "created" | "updated", "contact_id", "opportunity_id",
"task_id", "event_id"}`; `200 {..., "replayed": true}` para chave repetida; `401` token inválido;
`403` fonte desativada; `422 capture_failed` dados inválidos (fica no log, com "Reprocessar").

```bash
curl -X POST https://crm.integradata.app.br/api/v1/capture/webhook/site \
  -H 'Content-Type: application/json' -H 'X-Capture-Token: cap_...' \
  -d '{"name":"Maria Silva","whatsapp":"34999990000","business_type":"Clínica","message":"Quero automatizar a agenda"}'
```

## Saída: eventos do CRM para o n8n

Em **Configurações → Webhooks de saída**, cadastre a URL de um nó **Webhook** do n8n e escolha os
eventos. Cada envio é um `POST` JSON:

```json
{
  "id": "uuid-da-entrega",
  "event": "opportunity.stage_changed",
  "occurred_at": "2026-12-01T17:00:00+00:00",
  "data": {
    "id": "...", "title": "Maria Silva · Clínica", "status": "open",
    "stage": {"id": "...", "name": "Reunião agendada", "kind": "open"},
    "previous_stage": {"id": "...", "name": "Novo lead", "kind": "open"},
    "pipeline": {"id": "...", "name": "Prospecção (outbound)"},
    "contact": {"name": "Maria Silva", "whatsapp": "+5534999990000", "emails": [], "tags": ["Site"], "...": "..."},
    "url": "https://crm.integradata.app.br/pipeline/..."
  }
}
```

| Evento | Quando |
|---|---|
| `lead.captured` | Um envio de captura foi processado (`data.status` = `created` ou `updated`) |
| `contact.created` | Contato criado (tela, importação, API ou captura) |
| `opportunity.created` | Oportunidade criada |
| `opportunity.stage_changed` | Oportunidade mudou de etapa (inclui ganha/perdida em `data.stage.kind`) |

Headers: `X-CRM-Event`, `X-CRM-Delivery` (id único, use para não processar duas vezes) e
`X-CRM-Signature: sha256=<hex>`, o HMAC-SHA256 do corpo com o **segredo** mostrado na tela.
O corpo vai como JSON compacto **com as chaves em ordem alfabética**, então
`JSON.stringify($json.body)` no n8n reproduz exatamente o texto assinado. Para conferir: nó **Crypto**
(versão 1, ação Hmac, SHA256, campo Secret = segredo) sobre `JSON.stringify($json.body)` e compare
`'sha256=' + resultado` com o header (o fluxo "06 - Eventos do CRM" já faz isso). Se o destino não responder 2xx, o CRM tenta de novo após 1 min, 5 min,
15 min, 1 h e 4 h; o histórico e o "Reenviar agora" ficam na mesma tela.

## Formulários embutíveis

**Captura → Formulários → Novo formulário.** Escolha a fonte de captura (as regras do lead são as
dela), os campos (Nome sempre; pelo menos WhatsApp ou E-mail), textos e cor. Em **Código** você
copia o embed:

```html
<div data-crm-form="contato"></div>
<script src="https://crm.integradata.app.br/api/v1/forms/public/contato/embed.js" async></script>
```

Funciona em qualquer site (WordPress, landing pages, Linktree via link direto). O script cria um
iframe que ajusta a altura sozinho e envia junto `utm_*`, a página e o referrer. Depois do envio,
a página dispara o evento `crm-form:submitted` em `window` (útil para o Pixel/GA do site):

```js
window.addEventListener('crm-form:submitted', (e) => fbq('track', 'Lead'))
```

## Automações

Menu **Automações**: "quando acontecer X, se Y, faça Z". Gatilhos: lead capturado, contato criado,
oportunidade criada, oportunidade mudou de etapa, tarefa atrasada e contrato a vencer (30 dias).
Ações: criar tarefa (com `{{contact.name}}`, `{{title}}`, `{{stage.name}}`... no título), adicionar
tag, mover etapa, definir responsável e chamar webhook (POST JSON para o n8n). As execuções rodam no
worker em segundos e aparecem em "Últimas execuções".

## API REST com API Key

**Configurações → API Keys** cria chaves `crm_...` (leitura e escrita, ou só leitura). No n8n,
use Header Auth com `Authorization` = `Bearer crm_...` para chamar qualquer rota de `/api/v1`
(contatos, oportunidades, tarefas...), sem CSRF. Documentação interativa em `/docs`.

## Variáveis de ambiente reservadas

Já estão no `.env.example` (vazias por enquanto): `ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY`,
`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `EVOLUTION_API_URL`, `EVOLUTION_API_KEY`,
`ENCRYPTION_KEY`.
