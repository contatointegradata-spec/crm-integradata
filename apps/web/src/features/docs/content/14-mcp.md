## Claude (MCP)

O CRM fala com o **Claude** pelo protocolo MCP. Na conversa você pergunta e pede ações:
_"quais oportunidades estão paradas há mais de 7 dias?"_, _"cria uma tarefa para ligar para a
Clínica Bella amanhã às 10h"_, _"qual o ROAS da campanha de dezembro?"_.

### Conectar

1. Crie uma API Key em **Configurações › API Keys** (leitura e escrita, ou só leitura).
2. **Claude Code**:

```
claude mcp add --transport http crm-integradata https://crm.integradata.app.br/mcp --header "Authorization: Bearer crm_SUA_CHAVE"
```

3. **Claude Desktop** › Configurações › Desenvolvedor › Editar configuração:

```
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

### O que o Claude pode fazer

| Consultar                           | Fazer                                         |
| ----------------------------------- | --------------------------------------------- |
| Buscar contatos, ver ficha completa | Criar contato (recusa duplicado)              |
| Pipelines, oportunidades, tarefas   | Criar tarefa, nota e oportunidade             |
| Contratos, parcelas, MRR            | Mudar oportunidade de etapa                   |
| Resumo de marketing (CPL, ROAS)     | **Pausar** campanha da Meta (com confirmação) |

Também há prompts prontos: **Resumir conta**, **Preparar follow-up** e **Revisar pipeline da
semana**.

Segurança: não existe ação de excluir; campanhas só podem ser pausadas; limite de 120 chamadas por
minuto por chave; tudo fica no log de auditoria como `mcp.*`.
