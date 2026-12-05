# Fase 4 — MCP e busca de leads com IA (análise)

> **Histórico.** A busca de leads (Parte B) foi removida depois (ADR-063); o MCP continua.

> Documento de planejamento (02/12/2026). Nada aqui está implementado ainda; a Fase 4 começa com
> o "segue" do dono. Base: briefing §6 e §7, estado do código após a Fase 3 e o módulo Marketing.

## Objetivo e critério de pronto

Pedir em linguagem natural — no CRM (**Buscar leads**) ou pelo Claude via **MCP** — algo como
*"clínicas de estética em Patos de Minas sem site"* e **importar** os resultados como empresa +
contato (+ oportunidade opcional), sem duplicar o que já existe.

## O que já existe e será reaproveitado

| Peça | Onde | Uso na Fase 4 |
|---|---|---|
| API Keys com escopos (`read`/`write`) | `modules/api_keys` | Autenticação do MCP (`Authorization: Bearer crm_...`) |
| Captura com dedup e `ingest()` | `modules/capture` | Importar leads encontrados (dedup por telefone/e-mail) |
| Busca normalizada + `pg_trgm` | `modules/search`, `core/text.py` | "Já é meu contato?" por nome/telefone |
| Webhooks + automações | `modules/webhooks`, `modules/automations` | Avisar o n8n / criar tarefas quando importar |
| Rate limit em memória | `core/rate_limit.py` | MCP e busca por IA |
| `pgvector` (extensão já criada na 0001) | Postgres | Opcional: similaridade de nicho/empresa |
| Variáveis reservadas | `.env.example` | `ANTHROPIC_API_KEY`, `GOOGLE_PLACES_API_KEY` |

## Parte A — Servidor MCP (`/mcp`)

**Transporte:** Streamable HTTP no mesmo FastAPI (o Caddy já encaminha `/mcp`), com o SDK oficial
`mcp` para Python (servidor "FastMCP" montado como sub-app ASGI). Sem sessão de navegador: só
**API Key** Bearer.

**Tools (primeira leva)** — todas chamam os services existentes (mesmas validações e auditoria):

| Tool | Escopo | Observação |
|---|---|---|
| `search_contacts`, `get_contact`, `list_pipelines`, `list_opportunities`, `list_contracts`, `get_contract` | read | Respostas enxutas (campos principais + URL no CRM) |
| `create_contact`, `update_contact`, `add_note`, `create_task`, `create_opportunity`, `move_opportunity_stage` | write | Auditoria com `actor = dono da API Key` |
| `get_marketing_summary`, `list_campaigns` | read | Reaproveitam `marketing.service.summary` / `campaigns.list_campaigns` |
| `pause_campaign` | write | Só pausar (nunca ativar/gastar) e com `confirm: true` obrigatório |
| `search_leads`, `import_leads` | write | Parte B |

**Resources:** `crm://pipelines`, `crm://contact/{id}`, `crm://contract/{id}`,
`crm://dashboard/summary`. **Prompts:** "Resumir conta", "Preparar follow-up", "Revisar pipeline da
semana".

**Segurança:** escopo checado por tool; ações destrutivas (excluir, ativar campanha) **não
existem** no MCP; log de cada chamada (tool, argumentos sem dados sensíveis, duração) na auditoria
(`mcp.*`); rate limit por chave (ex.: 60 chamadas/min). Documentar em `docs/mcp.md` como plugar no
Claude Desktop/Claude Code e testar com o MCP Inspector.

## Parte B — Busca de leads por IA

```
Pedido em texto ──► 1. Interpretação (Claude, saída JSON validada por Pydantic)
                      { nicho, cidade, uf, raio_km, filtros{sem_site, min_avaliacoes,
                        nota_minima, tem_telefone, tem_instagram}, limite }
                  ──► 2. Descoberta: Google Places API (New) — Text Search
                        field mask enxuto, paginação, cache por placeId
                  ──► 3. Enriquecimento/filtro: site próprio? (vazio ou só rede social/diretório),
                        telefone → E.164 (celular = WhatsApp provável), Instagram por heurística,
                        dedupe contra a base ("já é meu contato")
                  ──► 4. Qualificação (opcional, Claude): nota 0–100 + motivo + 1ª mensagem sugerida
                  ──► Tela: resultados com checkbox → "Importar selecionados"
```

**Modelo de IA:** Claude (Anthropic API) com *tool use*/saída estruturada para a interpretação e a
qualificação; modelo rápido para interpretar e um mais capaz só na qualificação (custo baixo por
busca). Chave em `ANTHROPIC_API_KEY`.

**Google Places (New):** Text Search com `X-Goog-FieldMask` só com o necessário
(`places.id,displayName,formattedAddress,nationalPhoneNumber,websiteUri,rating,userRatingCount,
googleMapsUri,location`). Cache de 30 dias por `placeId` numa tabela `lead_places`; orçamento mensal
configurável (`LEADS_MONTHLY_BUDGET_USD`) e contador de chamadas — ao atingir, a tela avisa e para.

**Modelo de dados novo:** `lead_searches` (pedido, JSON interpretado, custo, quem), `lead_results`
(placeId, dados, score, motivo, status: novo/importado/descartado, contato vinculado),
`lead_places` (cache).

**Importação:** usa `capture.ingest` numa fonte "Busca IA" → empresa + contato + tag
`origem:busca-ia` + oportunidade opcional + tarefa de primeiro contato. Assim as automações e o n8n
recebem os leads como qualquer outro.

**Regras (LGPD e termos):** só dados públicos de empresas via API oficial (sem scraping); registrar
origem e base legal (legítimo interesse) no contato; opt-out fácil; **nunca** disparo em massa
automático — a primeira mensagem é sugestão para o vendedor enviar.

## Ordem sugerida (PRs pequenos)

1. **MCP somente leitura** (contatos, pipeline, contratos, resumo e marketing) + `docs/mcp.md`.
2. **MCP escrita** (notas, tarefas, oportunidades, mover etapa) com auditoria e rate limit.
3. **Busca IA — interpretação + Places + tela** (sem qualificação), com cache e orçamento.
4. **Importar selecionados** + dedupe + histórico de buscas.
5. **Qualificação por IA** (score + mensagem sugerida) e tools `search_leads`/`import_leads` no MCP.

## Custos estimados (ordem de grandeza)

| Item | Estimativa |
|---|---|
| Google Places Text Search (campos básicos/contato) | algumas dezenas de centavos de dólar por busca de 20 resultados; cache reduz repetições |
| Claude — interpretação | frações de centavo por busca |
| Claude — qualificação de 20 leads | poucos centavos por busca |

Os preços mudam: conferir as páginas oficiais de preços antes de ativar e manter o orçamento mensal.

## Riscos e decisões a tomar no "segue"

- **Chaves:** criar a chave do Google Places (com restrição de API) e a `ANTHROPIC_API_KEY`.
- **Instagram por heurística** pode errar; mostrar como "provável" e nunca bloquear a importação.
- **MCP público na internet:** manter só com API Key e rate limit; avaliar restringir por IP se o
  uso for só no computador do dono.
