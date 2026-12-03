## Contratos

### Modelos (templates)

**Configurações › Templates de contrato**. O editor é de texto rico e aceita **variáveis**, que
são trocadas pelos dados reais ao gerar o contrato:

| Variável                                       | Exemplo                                       |
| ---------------------------------------------- | --------------------------------------------- |
| `{{empresa.razao_social}}`, `{{empresa.cnpj}}` | Dados do cliente                              |
| `{{contratada.nome}}`, `{{contratada.cnpj}}`   | Dados da Integradata (do `.env`, `COMPANY_*`) |
| `{{valor}}`, `{{valor_extenso}}`               | R$ 1.500,00 · mil e quinhentos reais          |
| `{{vigencia_inicio}}`, `{{vigencia_fim}}`      | Datas do contrato                             |

Também há **cláusulas reutilizáveis** e um botão para criar um **modelo inicial** de prestação de
serviços (revise com o jurídico antes de usar).

### Ciclo do contrato

1. Na oportunidade **Ganha**, clique em **Gerar contrato** (ou crie em Contratos › Novo).
2. Status: rascunho → enviado → assinado → **ativo** → em renovação → encerrado/cancelado.
3. O texto tem **versões** e fica travado depois da assinatura. Baixe o **PDF** a qualquer momento.
4. Ao **ativar**, o CRM gera as **parcelas** (implantação parcelada + mensalidades até o fim).
   Marque como pagas com um clique; atrasadas aparecem em destaque.

### Alertas automáticos (todo dia)

- Tarefas 30, 15 e 7 dias antes do **vencimento** e do **reajuste**.
- Status "em renovação" perto do fim, **renovação automática** (com novas mensalidades) quando
  configurada, e encerramento.
- **MRR/ARR**, contratos a vencer, parcelas atrasadas e receita prevista × recebida aparecem em
  Contratos e no Hoje.
