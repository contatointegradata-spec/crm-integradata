# Leads do WhatsApp no CRM (sem planilha)

> Em produção desde 02/12/2026. Fluxos do n8n: **01** Prospecção (formulário), **02** Atendimento,
> **05** Lead do site, **07** Follow-up do CRM, **08** Prospecção disparada pelo CRM e **99** Migração
> (já executada: 4 leads + 3 serviços). Todos usam a credencial Bearer `crm-integradata`.

O CRM é o único lugar dos leads. Os fluxos do n8n conversam com ele pela API
(`Authorization: Bearer crm_...`, chave com escopo **write**, criada em Configurações › API Keys).

## Funil (pipeline "Prospecção (outbound)")

| Antes (status na planilha) | Agora (etapa) |
|---|---|
| NOVO / ABORDADO | Novo lead |
| RESPONDEU | Primeiro contato |
| QUALIFICADO | Qualificado |
| reunião marcada | Reunião agendada |

`FOLLOW_UP_ENVIADO` deixou de ser status: cada envio fica no histórico do follow-up e na timeline.

## Endpoints usados pelo n8n

| Fluxo | Chamada | O que faz |
|---|---|---|
| 02 Atendimento | `POST /api/v1/conversations/inbound` `{phone, text, name?}` | Cria o contato se for novo, registra a mensagem na timeline, move Novo lead → Primeiro contato e **para o follow-up** (o lead respondeu). Devolve o contexto do lead para o agente. |
| 02 Atendimento | `POST /api/v1/conversations/outbound` `{phone, text, kind}` | Registra o que foi enviado (`kind`: `ai`, `followup`, `human`, `prospecting`). |
| 02 Atendimento (tool `salvar_lead`) | `POST /api/v1/conversations/qualify` `{phone, name, interest, notes?}` | Leva a oportunidade para **Qualificado**, emite `lead.qualified` e inicia a cadência padrão. |
| 02 Atendimento (tool `consultar_servicos`) | `GET /api/v1/services?active=true` | Catálogo de serviços (Configurações › Serviços). |
| 01 Prospecção | `GET /api/v1/conversations/contact?phone=` | 404 se o número ainda não está no CRM (checagem de duplicado). |
| 02 Atendimento (tool `ver_horarios_livres`) | `GET /api/v1/calendar/availability?date=&days=3` | Horários livres (de 30 em 30 min) na agenda conectada, com `label` pronto: "qua, 03/12 às 10:00". |
| 02 Atendimento (tool `agendar_reuniao`) | `POST /api/v1/calendar/meetings` `{phone, start, topic?, email?, duration_min?}` | Cria o evento com **Google Meet** (convida o lead se houver e-mail), tarefa "Reunião", move para **Reunião agendada** e para o follow-up. Devolve `label` e `meet_link`. 409 `slot_taken` se o horário foi ocupado. |
| 07 Follow-up | `POST /api/v1/followups/{id}/sent` `{text}` / `/failed` `{error}` | Confirma o envio (agenda o próximo passo) ou registra a falha. |
| 99 Migração | `POST /api/v1/imports/leads-sheet`, `POST /api/v1/services/bulk` | Migração única da planilha (chave de um **administrador**). |

A captura (`/capture/webhook/{slug}`) também aceita esta API Key, então os fluxos usam uma credencial só.

O telefone pode vir em qualquer formato (`5534991234567`, `(34) 99123-4567`, com ou sem o 9).

## Prospecção disparada pelo CRM (fluxo 08)

Para mandar a primeira abordagem a um lead cadastrado no próprio CRM:

1. Crie a tag **Prospectar** (Configurações › Tags).
2. Em **Automações › Nova automação**:
   - Quando: **Contato criado**
   - Condição: **Tags** · contém · `Prospectar`
   - Ação: **Chamar webhook** · `https://n8n.2-25-185-223.sslip.io/webhook/crm-prospeccao`
3. Ao cadastrar um contato com WhatsApp e a tag **Prospectar**, o fluxo 08:
   - busca o contato no CRM pela API Key (o webhook só leva o id, então ninguém dispara para um
     número qualquer);
   - confere o WhatsApp e envia a mensagem de prospecção (a mesma do fluxo 01);
   - registra a mensagem na timeline.

Cada contato recebe a abordagem **uma vez só**, e quem tem consentimento "opt-out" é ignorado. Os
leads do formulário de prospecção (fluxo 01) não passam por aqui: o próprio fluxo 01 já envia.

## Follow-up e remarketing

Tela **Leads › Follow-up**: fila (próximos envios, cancelar), histórico (mensagens enviadas) e
cadências. Cada cadência tem:

- **gatilho**: lead qualificado no WhatsApp, oportunidade entrou numa etapa, ou remarketing
  (oportunidade perdida há N dias / sem conversa há N dias, verificado todo dia às 08:40);
- **passos**: "esperar X horas" + o **objetivo** da mensagem (a IA do n8n escreve o texto);
- **horário comercial** (padrão seg–sex, 8h–18h, horário de Brasília).

O follow-up para sozinho quando o lead responde, a oportunidade chega em "Reunião agendada", é
ganha ou perdida, ou o contato está com consentimento "opt-out". No máximo `FOLLOWUP_DAILY_LIMIT`
envios por dia (padrão 40); o excedente fica para o dia seguinte.

### Evento `followup.due` (CRM → fluxo 07)

A cada minuto o CRM procura passos vencidos e envia, pelo webhook de saída assinado (HMAC, igual ao
fluxo 06), o evento:

```json
{
  "id": "…", "event": "followup.due", "occurred_at": "2026-12-02T13:00:00+00:00",
  "data": {
    "followup_id": "…", "step": 1, "total_steps": 3,
    "objective": "Agradecer o contato, retomar o interesse e oferecer uma conversa rápida…",
    "cadence": "Lead qualificado (padrão)",
    "contact": {"id": "…", "name": "Bia", "whatsapp": "+5534991234567", "…": "…"},
    "interest": "Site",
    "history": [{"direction": "in", "text": "Oi, quero um site", "at": "…"}]
  }
}
```

O fluxo 07 confere a assinatura, pede à IA uma mensagem curta com o objetivo e o histórico, envia
pela Evolution e chama `POST /followups/{followup_id}/sent` com o texto. Sem confirmação em 2 horas o
CRM manda o evento de novo (até 3 tentativas).

**Configurar:** Configurações › Webhooks de saída › novo destino com a URL do Webhook do fluxo 07 e
o evento `followup.due`. Copie o segredo para o nó de verificação de assinatura.

## Google Agenda

Conexão em **Configurações › Integrações › Google Agenda › Conectar conta Google** (administrador).

Na primeira vez o CRM pede o **cliente OAuth** do Google (criado uma vez no Google Cloud):
1. [Google Cloud Console](https://console.cloud.google.com/): ative a **Google Calendar API** e
   configure a tela de permissão OAuth. Use "Interno" se a conta for do Google Workspace. Se for
   "Externo", clique em **Publicar app**: em modo "Teste" a conexão cai a cada 7 dias.
2. Credenciais › Criar credenciais › **ID do cliente OAuth** › "Aplicativo da Web". Cole a URI
   mostrada no CRM em **URIs de redirecionamento autorizados**, e não em "Origens JavaScript".
3. No CRM, cole o Client ID e o Client Secret e clique em **Salvar e conectar**. O segredo fica
   criptografado no banco, e o CRM leva você ao Google para autorizar a agenda.

Alternativa: `GOOGLE_OAUTH_CLIENT_ID` e `GOOGLE_OAUTH_CLIENT_SECRET` no `.env`. O cliente salvo
pela tela tem prioridade. Depois de editar o `.env`, rode `docker compose up -d api worker`,
porque o `restart` não relê o arquivo.

O refresh token fica criptografado no banco (`ENCRYPTION_KEY` do `.env` da VPS; o secret do
GitHub não é usado pelo CRM). Horários oferecidos: dias úteis, `MEETING_START_HOUR` a
`MEETING_END_HOUR`, com `MEETING_MIN_NOTICE_HOURS` de antecedência. A tela Hoje mostra os
compromissos do dia.

## Migração da planilha

1. Gere uma API Key de administrador (escopo write).
2. No n8n, rode o fluxo "99 - Migrar planilha → CRM" com `dry_run: true` e confira o relatório
   (`created`, `updated`, `by_stage`, `errors`).
3. Rode de novo com `dry_run: false`. Pode repetir: linhas já importadas são puladas.

Leads migrados não entram em cadência automaticamente (para não disparar mensagens em massa); se
quiser, coloque-os numa cadência pela API `POST /followups/runs`.
