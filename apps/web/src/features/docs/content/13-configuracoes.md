## Configurações

[Configurações](/configuracoes) reúne:

| Seção                 | Para quê                                            |
| --------------------- | --------------------------------------------------- |
| Tags                  | Criar, renomear e pintar tags                       |
| Campos personalizados | Campos extras em contatos, empresas e oportunidades |
| Perfil                | Seus dados e senha                                  |
| Pipelines e etapas    | Etapas, cores, probabilidade e tipo                 |
| Serviços              | Catálogo usado pela IA do WhatsApp                  |
| Templates de contrato | Modelos com variáveis e cláusulas                   |
| API Keys              | Chaves para n8n, scripts e o Claude (MCP)           |
| Webhooks de saída     | Avisar o n8n quando algo acontece no CRM            |
| Integrações           | Google Agenda e Meta                                |
| Log de auditoria      | Quem fez o quê e quando (só administradores)        |

## API Keys

1. **Configurações › API Keys › Nova chave**: dê um nome (ex.: `n8n`) e o escopo:
   - **Leitura e escrita**: para os fluxos do n8n e o Claude criar registros;
   - **Só leitura**: para relatórios e consultas.
2. A chave (`crm_...`) aparece **uma vez**. Guarde num lugar seguro (ex.: credencial do n8n).
3. Para usar: header `Authorization: Bearer crm_...` em qualquer rota de `/api/v1`.
4. **Revogar** corta o acesso na hora. A lista mostra quando cada chave foi usada pela última vez.

A documentação técnica da API fica em [/docs](/docs) (Swagger).

## Webhooks de saída

O CRM avisa outros sistemas (normalmente o n8n) quando algo acontece.

1. **Configurações › Webhooks de saída › Novo destino**: URL do nó Webhook do n8n e os eventos.
2. Copie o **segredo**: cada envio leva `X-CRM-Signature: sha256=...` (HMAC do corpo), para o
   n8n conferir que veio mesmo do CRM.
3. Se o destino não responder, o CRM tenta de novo após 1 min, 5 min, 15 min, 1 h e 4 h. O
   histórico e o botão **Reenviar agora** ficam na mesma tela.

| Evento                      | Quando                                 |
| --------------------------- | -------------------------------------- |
| `lead.captured`             | Envio de captura processado            |
| `contact.created`           | Contato criado                         |
| `opportunity.created`       | Oportunidade criada                    |
| `opportunity.stage_changed` | Mudou de etapa (inclui ganha/perdida)  |
| `lead.qualified`            | A IA do WhatsApp qualificou o lead     |
| `followup.due`              | Hora de enviar um follow-up (fluxo 07) |

## Log de auditoria

Registra login, criação, edição e exclusão de registros, mudanças de etapa, conexões de
integrações, campanhas criadas/ativadas/pausadas e ações feitas pelo Claude (MCP). Filtre por
ação, pessoa e data.
