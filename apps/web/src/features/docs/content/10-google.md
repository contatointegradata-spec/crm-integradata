## Google Agenda

Com a agenda conectada:

- a IA do WhatsApp oferece **horários livres** e **marca reuniões** com link do **Google Meet**
  (convidando o lead quando há e-mail);
- a reunião vira tarefa e a oportunidade vai para **Reunião agendada**;
- a tela **Hoje** mostra os compromissos do dia.

### Conectar

1. [Configurações › Integrações](/configuracoes?secao=integracoes) › Google Agenda › **Conectar
   conta Google** (precisa ser administrador).
2. Na primeira vez o CRM pede o **cliente OAuth** do Google (feito uma vez no Google Cloud):
   1. Em console.cloud.google.com, ative a **Google Calendar API**.
   2. Configure a **tela de permissão OAuth**. Se for "Externo", clique em **Publicar app**: em
      modo "Teste" a conexão cai a cada 7 dias.
   3. **Credenciais › Criar credenciais › ID do cliente OAuth › Aplicativo da Web**.
   4. Cole a URI que o CRM mostra em **URIs de redirecionamento autorizados** (não em "Origens
      JavaScript").
   5. Copie o **Client ID** e o **Client Secret** para o CRM e clique em **Salvar e conectar**.
3. Escolha a conta Google da agenda e autorize. O card mostra **Conectado** com o e-mail.

O segredo e o token ficam **criptografados** no banco. Para trocar de conta: **Desconectar** e
conectar de novo. Para trocar o cliente OAuth: **Trocar credenciais OAuth**.

### Horários oferecidos

Dias úteis, entre `MEETING_START_HOUR` e `MEETING_END_HOUR` (no `.env`), de 30 em 30 minutos, com
`MEETING_MIN_NOTICE_HOURS` de antecedência mínima. Horários ocupados na agenda não aparecem.
