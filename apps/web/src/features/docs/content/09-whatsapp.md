## WhatsApp e n8n

O WhatsApp roda no **n8n** com a **Evolution API**. O CRM guarda tudo e decide quando agir; o n8n
manda e recebe as mensagens.

### Fluxos

| Fluxo                      | O que faz                                                                                                       |
| -------------------------- | --------------------------------------------------------------------------------------------------------------- |
| **01 Prospecção**          | Formulário do n8n: você informa o número e o fluxo dispara a abordagem e cadastra no CRM                        |
| **02 Atendimento**         | Agente de IA que responde no WhatsApp: consulta serviços, qualifica, oferece horários e agenda reunião com Meet |
| **05 Lead do site**        | Formulário do site → CRM (fonte `automacao-site-leads`) + confirmação no WhatsApp                               |
| **06 Eventos do CRM**      | Recebe os eventos do CRM (webhooks de saída)                                                                    |
| **07 Follow-up**           | Recebe `followup.due`, a IA escreve a mensagem e envia; confirma no CRM                                         |
| **08 Prospecção pelo CRM** | Disparado pela automação "Contato criado + tag Prospectar"                                                      |
| **99 Migração**            | Usado uma vez para trazer os leads da planilha antiga                                                           |

### Credenciais no n8n

- **crm-integradata** (Bearer): `Authorization: Bearer crm_...`, uma API Key com escrita criada
  em [Configurações › API Keys](/configuracoes?secao=api). Todos os fluxos usam esta.
- **Evolution**: chave da instância do WhatsApp.
- **Gemini/Claude**: chave do modelo de IA do agente.

Se trocar a API Key no CRM, atualize a credencial **crm-integradata** no n8n.

### Webhooks de saída usados pelos fluxos

Em [Configurações › Webhooks de saída](/configuracoes?secao=webhooks):

| Destino (URL do Webhook do n8n) | Eventos                                                                                                  |
| ------------------------------- | -------------------------------------------------------------------------------------------------------- |
| Fluxo 06                        | `lead.captured`, `contact.created`, `opportunity.created`, `opportunity.stage_changed`, `lead.qualified` |
| Fluxo 07                        | `followup.due`                                                                                           |

Cada destino tem um **segredo**. Os fluxos conferem a assinatura `X-CRM-Signature` com ele. Se
**regenerar o segredo**, cole o novo no nó "Calcular Assinatura" do fluxo correspondente.

### Prospectar um contato pelo CRM

1. Crie a tag **Prospectar** (uma vez).
2. Crie a automação: **Contato criado** › se **Tags contém Prospectar** › **Chamar webhook** com a
   URL do fluxo 08 (uma vez).
3. Cadastre o contato com o WhatsApp e a tag **Prospectar**. Pronto: a mensagem sai.

Cada contato recebe a abordagem **uma vez só**; quem está em opt-out é ignorado. A mensagem muda
se o contato for empresa ou pessoa (usa o primeiro nome).

### Testar

Mande uma mensagem de outro WhatsApp para o número da empresa: o contato aparece no CRM em
segundos, na etapa **Primeiro contato**, com a conversa na timeline.
