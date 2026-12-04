## Vendas (Kiwify e Shopify)

O menu **Vendas** (atalho `G` + `V`) mostra os pedidos que chegam da **Kiwify** e da **Shopify**.
Você não precisa digitar nada: a plataforma avisa o CRM a cada venda e o CRM organiza o resto.

### O que acontece com cada pedido

| Na plataforma                                  | No CRM                                                                                                                                                                             |
| ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Compra aprovada / pedido pago                  | Contato vira **cliente** (tag `cliente-kiwify` ou `cliente-shopify`), oportunidade **ganha** com o valor, evento `sale.paid` e compra enviada à Meta (Conversions API, `Purchase`) |
| Boleto ou Pix gerado / pedido criado sem pagar | Pedido **Aguardando pagamento** (contato como lead)                                                                                                                                |
| Reembolso ou chargeback                        | Oportunidade vai para **Perdido** ("Reembolso na Kiwify"), evento `sale.refunded`                                                                                                  |
| Carrinho abandonado (Kiwify)                   | Contato **lead** com a tag `carrinho-abandonado`, evento `sale.abandoned`                                                                                                          |
| Pedido cancelado (Shopify)                     | Pedido **Cancelado**                                                                                                                                                               |

- O contato é encontrado pelo **e-mail** ou **telefone**; se não existir, é criado.
- O mesmo aviso repetido não duplica nada. Uma venda paga não volta para "aguardando".
- As UTMs do pedido (`utm_source`, `utm_campaign`…) aparecem na coluna **Origem**.
- Use a tag `carrinho-abandonado` numa [automação](#automacoes) ou cadência de follow-up para
  recuperar a venda.

### Configurar a Kiwify

1. No CRM: **Configurações › Integrações › Vendas**, card **Kiwify**. Copie a **URL do webhook**.
2. Na Kiwify: **Apps › Webhooks › Criar webhook**. Cole a URL, escolha os produtos (ou todos) e
   marque os eventos: compra aprovada, compra reembolsada, chargeback, carrinho abandonado,
   boleto gerado e Pix gerado.
3. Copie o **token** que a Kiwify mostra, cole em **Token do webhook** no CRM e clique em **Salvar**.

### Configurar a Shopify

1. No CRM: card **Shopify**. Copie a **URL do webhook**.
2. Na Shopify: **Configurações › Notificações › Webhooks › Criar webhook**, formato **JSON**,
   um para cada evento: **Criação de pedido**, **Pagamento de pedido**, **Cancelamento de
   pedido** e **Criação de reembolso**.
3. No fim da página de webhooks, copie a **chave de assinatura** ("Seus webhooks serão assinados
   com…") e cole no CRM, junto com o **domínio da loja** (`sualoja.myshopify.com`). Salve.

### Opções

- **Pipeline das vendas**: onde as oportunidades ganhas entram (padrão: o pipeline principal).
- **Enviar a compra para a Meta**: com o [Pixel e a Conversions API](#meta-facebook-e-instagram) configurados, cada
  venda paga vira um evento `Purchase` — as campanhas otimizam para quem compra de verdade.
  Desligue se a página de vendas já manda o `Purchase` pelo próprio Pixel, para não contar duas vezes.
- **Receber pedidos**: desligado, o CRM recusa os avisos (a plataforma tenta de novo depois).

### Segurança

- O token e a chave ficam **criptografados** no banco; a tela mostra só o final.
- Avisos sem assinatura válida são recusados (`401`); na Shopify, também os de outra loja (`403`).
