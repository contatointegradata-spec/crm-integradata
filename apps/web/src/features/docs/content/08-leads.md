## Buscar leads com IA

[Leads › Buscar leads](/leads). Escreva o que procura, do jeito que falaria:
_"clínicas de estética em Patos de Minas que não têm site"_.

Como funciona:

1. O **Claude** entende o pedido e monta os critérios (nicho, cidade, filtros).
2. O **Google Places** devolve as empresas (até 60), com telefone, site, avaliações e endereço.
3. O CRM enriquece: celular provável (WhatsApp), se tem **site próprio** (Instagram e Linktree não
   contam), Instagram e se **já é seu contato**.
4. A IA dá uma **nota de 0 a 100**, o motivo e uma **primeira mensagem sugerida**.
5. Você marca os que quer e clica em **Importar**: vira contato + empresa + tarefa (e
   oportunidade, se marcar), com a tag `origem:busca-ia`.

Regras: só dados públicos de empresas pela API oficial; **nada é enviado automaticamente** (a
mensagem é sugestão); importar de novo não duplica; base legal LGPD "legítimo interesse".

### Configurar

| O quê                  | Onde                                                                                                 |
| ---------------------- | ---------------------------------------------------------------------------------------------------- |
| Chave do Claude        | `ANTHROPIC_API_KEY` no `.env` do servidor (console.anthropic.com)                                    |
| Chave do Google Places | `GOOGLE_PLACES_API_KEY` no `.env` (Google Cloud › Places API (New), chave restrita a essa API)       |
| Orçamento mensal       | `LEADS_MONTHLY_BUDGET_USD` (padrão US$ 20). O gasto do mês aparece na tela; ao atingir, a busca para |

> A Places API é paga (o Google dá um crédito mensal). Enquanto a chave não estiver configurada, a
> tela avisa e a busca fica desligada; o resto do CRM funciona normalmente.

## Funil do WhatsApp

Os leads do WhatsApp andam sozinhos no pipeline **Prospecção (outbound)**:

| Acontece no WhatsApp                    | Etapa no CRM     |
| --------------------------------------- | ---------------- |
| Lead cadastrado ou abordado             | Novo lead        |
| Lead respondeu                          | Primeiro contato |
| IA qualificou (salvou nome e interesse) | Qualificado      |
| IA marcou reunião no Google Agenda      | Reunião agendada |

Cada mensagem recebida ou enviada fica na **timeline** do contato.

## Catálogo de serviços

**Configurações › Serviços**: nome, categoria, descrição, preço "a partir de", observação de preço, prazo e se está ativo. A IA do atendimento
(fluxo 02) consulta esse catálogo para responder o que a Integradata oferece. Mantenha atualizado.

## Follow-up e remarketing

[Leads › Follow-up](/leads/follow-up) tem três abas:

- **Fila**: próximos envios, com opção de cancelar.
- **Histórico**: o que foi enviado, para quem e quando.
- **Cadências**: as regras.

Cada **cadência** tem:

| Parte   | Opções                                                                                                                                                   |
| ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Gatilho | Lead qualificado no WhatsApp · oportunidade entrou numa etapa · remarketing (perdida há N dias, ou sem conversa há N dias, verificado todo dia às 08:40) |
| Passos  | "Esperar X horas" + o **objetivo** da mensagem. A IA do n8n escreve o texto com base no objetivo e no histórico da conversa                              |
| Horário | Horário comercial (padrão seg–sex, 8h–18h, Brasília)                                                                                                     |

A cadência padrão "Lead qualificado (padrão)" manda 3 mensagens: 2 h, 48 h e 120 h depois da
qualificação.

O follow-up **para sozinho** quando o lead responde, chega em "Reunião agendada", a oportunidade é
ganha ou perdida, ou o contato está em opt-out. Limite de envios por dia: `FOLLOWUP_DAILY_LIMIT`
(padrão 40); o que passar fica para o dia seguinte.
