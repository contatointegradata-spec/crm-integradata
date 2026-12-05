## Prospecção por nicho

O menu **Prospecção** (atalho `G` + `N`) manda a **primeira mensagem no WhatsApp** para as
empresas que você marca com a tag de um nicho (Barbearia, Clínicas, Agro...). A IA escreve uma
mensagem diferente para cada empresa, usando o **roteiro do nicho** e os dados dela (nome, cidade,
avaliação no Google, se tem site ou Instagram).

### Como funciona

1. **Nichos**: crie um nicho para cada tag, com as **dores** típicas, a **oferta** da Integradata,
   o **tom de voz** e instruções extras. O CRM cria sozinho a automação `Prospecção · <tag>`.
2. **Marque a tag** nas empresas: em **Empresas**, selecione as empresas e use **Adicionar tag**
   (ou importe a planilha já com a coluna de tags). Cada empresa entra na **fila** do nicho.
3. A cada minuto o CRM libera **uma** empresa da fila para o n8n (fluxo **09**), respeitando o
   ritmo configurado. O n8n confere se o número tem WhatsApp, a IA escreve a mensagem e ela é
   enviada.
4. Quando a mensagem sai, o CRM cria o **contato** (vinculado à empresa) e a **oportunidade** em
   **Novo lead** no pipeline "Prospecção (outbound)". A mensagem aparece na timeline.
5. Quando a empresa responde, o agente de atendimento (fluxo 02) recebe o **roteiro do nicho** e
   continua a conversa no mesmo tom: qualifica, consulta serviços e agenda a reunião.

Marcar 300 empresas de uma vez é seguro: elas só entram na fila, e a fila anda devagar.

### Quem não recebe mensagem

A empresa fica como **Pulada** na fila quando:

- não tem telefone, ou o número não tem WhatsApp;
- o contato com esse número pediu para não receber mensagens;
- já existe uma conversa aberta com esse número no funil.

A mesma empresa não entra duas vezes na fila do mesmo nicho (a não ser depois de um **teste**,
um **cancelamento** ou uma **falha**).

### Modo teste (comece por aqui)

Em **Prospecção › Configurações**, ligue o **Modo teste** e informe o **seu WhatsApp**:

- todas as mensagens vão para o seu número, começando com `[TESTE · nome da empresa]`;
- sai uma por minuto, a qualquer hora (ignora a janela de horário);
- nada é criado no funil, só um registro na timeline da empresa;
- responda pelo seu WhatsApp: o agente atende você como se fosse aquela empresa, com o roteiro do
  nicho do último teste.

A prospecção nasce **pausada e em modo teste**. Desmarque **Pausar** para começar.

Quando gostar das mensagens, desligue o modo teste. O CRM pede confirmação: a partir daí as
mensagens vão para os números reais das empresas.

### Ritmo dos envios reais

| Opção                 | Padrão         | Para que serve                             |
| --------------------- | -------------- | ------------------------------------------ |
| Limite por dia        | 30             | Máximo de primeiras mensagens por dia      |
| Das / Até             | 9h às 17h      | Janela de envio (horário de Brasília)      |
| Só de segunda a sexta | ligado         | Não envia no fim de semana                 |
| Intervalo mín. / máx. | 5 a 10 minutos | Espera sorteada entre uma mensagem e outra |

Ritmo lento e intervalos variados diminuem o risco de o WhatsApp bloquear o número.

### Fila

A aba **Fila** mostra cada empresa com a situação: **Na fila**, **Enviando**, **Enviada**,
**Teste enviado**, **Pulada** (com o motivo), **Falhou** ou **Cancelada**, e o texto que a IA
escreveu. Dá para **cancelar** uma empresa ou **esvaziar a fila**.

Se o n8n não confirmar um envio em 2 horas, a empresa volta para a fila (até 3 tentativas).

### Configurar no n8n (uma vez)

1. No CRM: **Configurações › Integrações › Webhooks › Novo destino**. URL:
   `https://n8n.2-25-185-223.sslip.io/webhook/crm-prospeccao-nicho`, evento
   **Prospecção: hora da 1ª mensagem**. Salve e copie o **segredo**.
2. No n8n, abra o fluxo **09 - Prospecção por nicho**, nó **Calcular Assinatura**: cole o segredo
   no campo **Secret** e **publique** o fluxo.
3. Sem esse destino a fila não anda; a tela Prospecção avisa no topo.
