## Pipeline

As oportunidades de venda, etapa por etapa. Troque de pipeline no seletor do topo da tela.

| Pipeline                  | Para quê                                                                                                                        |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| **Prospecção (outbound)** | Leads do WhatsApp, do site e da prospecção: Novo lead → Primeiro contato → Qualificado → Reunião agendada → ... → Ganha/Perdida |
| **Projetos/Vendas**       | Propostas e projetos em negociação                                                                                              |

### Três visões

- **Kanban**: arraste o card para mudar de etapa.
- **Lista**: tabela com filtros e exportação CSV.
- **Previsão**: valor ponderado pela probabilidade de cada etapa, por mês e por etapa.

### Oportunidade

- **Valor único** (implantação) e/ou **recorrente** (MRR), previsão de fechamento, produtos.
- **Perdida** pede o motivo (vira relatório). **Ganha** oferece gerar o contrato.
- Mudanças de etapa ficam no histórico e disparam o evento `opportunity.stage_changed`
  (automações e webhooks).

### Configurar etapas

**Configurações › Pipelines e etapas**: nome, cor, probabilidade (%) e tipo (aberta, ganha,
perdida). Dá para criar outros pipelines.

> Nas etapas do pipeline de prospecção, **Qualificado** e **Reunião agendada** são usadas pelos
> fluxos do WhatsApp. Pode renomear a cor, mas mantenha os nomes.
