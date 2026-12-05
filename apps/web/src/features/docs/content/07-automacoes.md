## Automações

"Quando acontecer **X**, se **Y**, faça **Z**". Menu [Automações](/automacoes) › **Nova automação**.

### Gatilhos (quando)

| Gatilho                     | Quando dispara                                                       |
| --------------------------- | -------------------------------------------------------------------- |
| Lead capturado              | Um envio de captura foi processado (site, n8n, formulário, Lead Ads) |
| Contato criado              | Em qualquer lugar: tela, importação, API, captura                    |
| Oportunidade criada         | Nova oportunidade                                                    |
| Oportunidade mudou de etapa | Inclui ganha e perdida                                               |
| Tarefa atrasada             | Verificado uma vez por dia                                           |
| Contrato a vencer           | Até 30 dias antes do fim da vigência (verificado todo dia)           |
| Tag adicionada à empresa    | Tag nova numa empresa (tela, ação em massa, importação)              |

### Condições (se)

Compare campos do evento: **igual**, **diferente**, **contém**, **não contém**, **vazio**,
**preenchido**. Exemplos: "Tags contém Prospectar", "Etapa é Reunião agendada", "Fonte é site".
Sem condição, a automação roda sempre.

### Ações (faça)

| Ação                   | Exemplo                                                                       |
| ---------------------- | ----------------------------------------------------------------------------- |
| Criar tarefa           | "Ligar para {{contact.name}}", com prazo e responsável                        |
| Adicionar tag          | Marcar todo lead do Lead Ads com "Campanha dezembro"                          |
| Mover etapa            | Lead do site direto para "Primeiro contato"                                   |
| Definir responsável    | Distribuir leads                                                              |
| Chamar webhook         | POST JSON para um fluxo do n8n (ex.: o fluxo 08 de prospecção)                |
| Prospectar no WhatsApp | Põe a empresa na fila de um [nicho](#prospeccao) (criada sozinha com o nicho) |

Os textos aceitam variáveis como `{{contact.name}}`, `{{title}}` e `{{stage.name}}`. As execuções
rodam em segundos no worker e aparecem em **Últimas execuções**, com o motivo de erro quando houver.

### Exemplo pronto: prospecção pelo CRM

- Quando: **Contato criado**
- Se: **Tags** contém `Prospectar`
- Faça: **Chamar webhook** › URL do fluxo 08 do n8n

Cadastre um contato com WhatsApp e a tag **Prospectar**: a mensagem de prospecção sai pelo
WhatsApp. Detalhes em [WhatsApp e n8n](#whatsapp-e-n8n).
