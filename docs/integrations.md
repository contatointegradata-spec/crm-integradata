# Integrações

Cada integração fica em `apps/api/app/integrations/<nome>/`, atrás de uma interface própria
(adaptador). Ligar ou trocar um fornecedor não exige mexer no resto do sistema.

| Integração | Situação | Fase |
|---|---|---|
| **n8n**: webhooks de entrada (captura de leads) | Em andamento | 3 |
| **n8n**: webhooks de saída (eventos do CRM, HMAC + retentativas) | Em andamento | 3 |
| **API Keys** para n8n/scripts/MCP | Em andamento | 3 |
| **Google OAuth2** (tokens criptografados com Fernet) | Estrutura na 3, conexão real depois | 3+ |
| Google Calendar / Gmail / Sheets | Adaptadores com `NotImplemented` + testes de contrato | 3+ |
| **Google Places API (New)**: busca de leads | Em andamento | 4 |
| **WhatsApp** via Evolution API (instância já existe na VPS) | Estrutura na 3, ativação depois | 3+ |
| **Anthropic (Claude)** via interface `LLMProvider` | Em andamento | 4 |
| Assinatura eletrônica (`SignatureProvider`: Autentique, ClickSign, D4Sign) | Futuro | — |

## n8n (prévia do que entra na Fase 3)

**Entrada:** `POST /api/v1/capture/webhook/{source}` com token por fonte, mapeamento de campos,
idempotência e log de capturas com "reprocessar".

**Saída:** eventos `contact.created`, `opportunity.stage_changed`, `contract.signed`,
`contract.expiring`, `task.overdue`... enviados para a URL configurada, com assinatura
`X-CRM-Signature: sha256=<hmac>` e retentativas com backoff exponencial.

Exemplos de fluxos n8n (JSON importável) serão adicionados aqui na Fase 3.

## Variáveis de ambiente reservadas

Já estão no `.env.example` (vazias por enquanto): `ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY`,
`GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `EVOLUTION_API_URL`, `EVOLUTION_API_KEY`,
`ENCRYPTION_KEY`.
