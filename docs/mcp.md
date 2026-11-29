# Servidor MCP — em andamento (Fase 4)

O CRM será exposto como servidor **MCP** em `/mcp` (transporte *streamable HTTP*, FastMCP),
autenticado por **API Key** (`Authorization: Bearer`). Assim o Claude (Desktop, Code ou outro
cliente MCP) poderá consultar e operar o CRM por conversa.

## O que já está pronto (Fase 0)

- Pacote reservado: `apps/api/app/mcp/`.
- O Caddy já encaminha `/mcp` para a API.
- Trilha de auditoria (`audit_logs`), que vai registrar cada chamada MCP.

## Planejado

**Tools:** `search_contacts`, `get_contact`, `create_contact`, `update_contact`, `add_note`,
`create_task`, `list_pipelines`, `list_opportunities`, `create_opportunity`,
`move_opportunity_stage`, `list_contracts`, `get_contract`, `search_leads`, `import_leads`.

**Resources:** `crm://pipelines`, `crm://contact/{id}`, `crm://contract/{id}`, `crm://dashboard/summary`.

**Prompts:** "Resumir conta", "Preparar follow-up", "Revisar pipeline da semana".

**Segurança:** escopos por API Key (leitura / escrita / admin); ferramentas destrutivas
desligadas por padrão e com confirmação explícita; log de todas as chamadas; rate limit.

## Como conectar (rascunho, será validado na Fase 4)

```bash
# Claude Code
claude mcp add --transport http crm-integradata https://crm.integradata.com.br/mcp \
  --header "Authorization: Bearer <sua-api-key>"

# Testar localmente com o MCP Inspector
npx @modelcontextprotocol/inspector
# → Transport: Streamable HTTP · URL: http://localhost:8080/mcp · Header Authorization
```
