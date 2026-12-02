# Servidor MCP do CRM

O CRM é um servidor **MCP** em `https://crm.integradata.app.br/mcp` (transporte *streamable HTTP*,
sem estado, SDK oficial `mcp` 2.x). Com ele, o Claude (Desktop, Code ou outro cliente MCP) consulta
e opera o CRM por conversa: "quais oportunidades estão paradas?", "cria uma tarefa para ligar para a
Clínica Bella amanhã", "qual foi o ROAS da campanha de dezembro?".

## 1. Criar a API Key

**Configurações › API Keys › Nova chave**:
- **Leitura e escrita** para criar contatos, notas, tarefas e oportunidades;
- **Só leitura** para apenas consultar.

A chave (`crm_...`) aparece uma vez. As ações feitas pelo MCP ficam na auditoria como `mcp.*`,
em nome de quem criou a chave.

## 2. Conectar

**Claude Code**

```bash
claude mcp add --transport http crm-integradata https://crm.integradata.app.br/mcp --header "Authorization: Bearer crm_SUA_CHAVE"
```

**Claude Desktop** (Configurações › Desenvolvedor › Editar configuração, `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "crm-integradata": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://crm.integradata.app.br/mcp",
               "--header", "Authorization: Bearer crm_SUA_CHAVE"]
    }
  }
}
```

**Testar** com o MCP Inspector:

```bash
npx @modelcontextprotocol/inspector
```

Transport *Streamable HTTP*, URL `http://localhost:8080/mcp`, header `Authorization: Bearer crm_...`.

## 3. O que o Claude pode fazer

| Tool | Escopo | O que faz |
|---|---|---|
| `search_contacts` | leitura | Busca por nome, telefone, e-mail ou empresa |
| `get_contact` | leitura | Ficha com timeline recente, oportunidades e tarefas abertas |
| `list_pipelines` | leitura | Pipelines e etapas |
| `list_opportunities` | leitura | Oportunidades (abertas, ganhas, perdidas) |
| `list_tasks` | leitura | Tarefas (todas, atrasadas, hoje, semana) |
| `list_contracts` · `get_contract` | leitura | Contratos, vencimentos e parcelas |
| `get_dashboard_summary` | leitura | MRR, contratos a vencer, parcelas, pipeline |
| `get_marketing_summary` | leitura | Investimento, leads, CPL e ROAS real por campanha (Meta) |
| `create_contact` | escrita | Cria contato (recusa duplicado por telefone/e-mail) |
| `add_note` | escrita | Nota na timeline |
| `create_task` | escrita | Tarefa com prazo, tipo e prioridade |
| `create_opportunity` | escrita | Oportunidade (valor/MRR) no pipeline |
| `move_opportunity_stage` | escrita | Muda de etapa (aceita o nome da etapa) |
| `pause_campaign` | escrita | **Só pausa** campanha da Meta, com `confirm=true` |

**Resources:** `crm://pipelines`, `crm://dashboard/summary`, `crm://contact/{id}`,
`crm://contract/{id}`.

**Prompts:** "Resumir conta" (`resumir_conta`), "Preparar follow-up" (`preparar_follow_up`),
"Revisar pipeline da semana" (`revisar_pipeline`).

## Segurança

- Só com API Key válida (401 sem ela). Chaves só de leitura não escrevem.
- Não existe tool de excluir. Campanhas só podem ser pausadas, e com confirmação explícita.
- Limite de 120 chamadas por minuto por chave.
- Cada escrita é auditada (`mcp.create_contact`, `mcp.move_opportunity_stage`...).
- Revogar a chave em Configurações › API Keys corta o acesso na hora.
