## Captura de leads

Tudo o que chega de fora (site, n8n, formulários, Lead Ads, busca por IA) passa pela Captura. Cada
**fonte** tem regras: que tags colocar, status do contato, responsável, se cria oportunidade (em
qual pipeline e etapa) e se cria tarefa de primeiro contato.

O CRM **não duplica**: se o e-mail ou telefone já existe, ele atualiza o contato e registra o
novo envio na timeline.

### Criar uma fonte

1. [Captura](/captura) › **Nova fonte**: nome (ex.: "Site") e identificador (ex.: `site`).
2. Defina as regras e salve.
3. Copie a **URL** e o **token**. O token aparece uma vez; se perder, gere outro (o antigo para de
   funcionar).

### Enviar leads (n8n ou qualquer sistema)

| Campo        | Valor                                                                                                                    |
| ------------ | ------------------------------------------------------------------------------------------------------------------------ |
| Método       | `POST`                                                                                                                   |
| URL          | `https://crm.integradata.app.br/api/v1/capture/webhook/<identificador>`                                                  |
| Autenticação | header `X-Capture-Token: <token>` ou `Authorization: Bearer crm_...` (API Key com escrita)                               |
| Opcional     | header `Idempotency-Key` (o mesmo envio repetido não duplica)                                                            |
| Corpo (JSON) | `name`, `email`, `phone`/`whatsapp`, `company`, `business_type`, `message`, `city`, `state`, `utm_*`, `page`, `referrer` |

É obrigatório o nome e um e-mail ou telefone. Campos em português também valem (`nome`,
`telefone`, `empresa`, `cidade`...).

### Log de envios

A tela mostra cada envio recebido: criado, atualizado ou com erro. Envios com erro podem ser
**reprocessados** depois de corrigir a regra.

## Formulários embutíveis

Formulários do próprio CRM para colocar no site, landing pages ou link na bio.

1. **Captura › Formulários › Novo formulário**.
2. Escolha a **fonte** (as regras do lead são as dela), os campos (nome sempre; WhatsApp e/ou
   e-mail), textos, botão e cor.
3. Em **Código**, copie o embed e cole no site:

```
<div data-crm-form="contato"></div>
<script src="https://crm.integradata.app.br/api/v1/forms/public/contato/embed.js" async></script>
```

O formulário ajusta a altura sozinho, guarda as UTMs e a página de origem e tem proteção contra
robôs e envios em massa. Também dá para usar o **link direto** (bom para Linktree e bio do
Instagram).

Depois do envio, o site recebe o evento `crm-form:submitted` (útil para o Pixel da Meta):

```
window.addEventListener('crm-form:submitted', () => fbq('track', 'Lead'))
```
