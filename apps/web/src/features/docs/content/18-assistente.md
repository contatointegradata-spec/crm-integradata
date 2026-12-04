## Assistente IA

O menu **Assistente IA** (atalho `G` + `I`) é um chat com o Claude dentro do CRM. Ele usa as
**mesmas ferramentas do MCP** (veja [Claude (MCP)](#claude-mcp)): consulta dados reais e monta
registros com as mesmas regras e a mesma auditoria da tela.

### O que ele faz

- **Consulta**: contatos, pipeline, tarefas, contratos, painel financeiro e marketing da Meta.
- **Monta**: cria contatos, tarefas, oportunidades e notas, e move oportunidades de etapa.
- **Marketing** (só administradores): pausa campanhas, busca leads com IA e importa leads.

Exemplos de pedidos:

- "Quais oportunidades estão paradas há mais de 7 dias? Sugira o próximo passo de cada."
- "Resuma o marketing dos últimos 30 dias e diga qual campanha pausar."
- "Cadastre a Ana Souza (+5534999990000) e crie uma tarefa de ligar amanhã às 10h."

### Confirmação antes de gravar

Consultas rodam direto. Tudo o que **grava** algo aparece como **Confirme antes de executar**
com os dados que a IA preencheu. Nada é gravado até você clicar em **Executar**. Em **Não
executar**, a IA é avisada e segue a conversa sem fazer a ação.

### Onde fica a conversa

A conversa fica **só nesta aba do navegador** (o servidor não guarda o histórico). **Nova
conversa** limpa tudo. Conversas muito longas pedem para começar de novo.

### Configuração

- Usa a `ANTHROPIC_API_KEY` do `.env` (a mesma da busca de leads).
- O modelo vem de `ASSISTANT_MODEL` (padrão `claude-opus-5-5`).
- Sem a chave, a tela mostra um aviso e não chama a IA.
- Custo: cada mensagem é cobrada pela Anthropic por tokens; perguntas que consultam muitos dados
  custam mais.
