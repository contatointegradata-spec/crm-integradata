## Importar empresas (planilha)

A prospecção é feita fora do CRM (por exemplo, o buscador de CNPJ no Colab). Depois de tratar a
planilha, importe em [Empresas](/empresas) › **Importar**. As empresas entram **sem tag** (a não
ser que você preencha "Tags para todos" ou a coluna de tags) e **sem contato**, então nenhuma
automação é disparada.

1. No Excel ou Google Planilhas, salve como **CSV** (separador `;` ou `,`; UTF-8 ou o padrão do
   Excel). Primeira linha com os nomes das colunas; até 5.000 linhas por vez.
2. Clique em **Importar**, escolha o arquivo e confira o mapeamento: se as colunas tiverem os
   nomes da tabela abaixo, o CRM reconhece sozinho.
3. Em **Se já existir** (mesmo CNPJ): _pular_, _atualizar_ ou _criar mesmo assim_.
4. **Simular** mostra os erros linha a linha sem gravar nada; depois clique em **Importar**.

| Coluna (nome reconhecido) | Campo               | Formato                                                                     |
| ------------------------- | ------------------- | --------------------------------------------------------------------------- |
| `Nome fantasia`           | Nome                | **Obrigatório** (se vazio, usa a razão social)                              |
| `Razão social`            | Razão social        | Texto                                                                       |
| `CNPJ`                    | CNPJ                | Com ou sem pontuação; precisa ser válido. Chave para achar duplicadas       |
| `E-mail`                  | E-mail              | `contato@empresa.com.br`                                                    |
| `Telefone`                | Telefone            | `(34) 99999-0000`, `34999990000` ou `+5534999990000`. Celular com o 9       |
| `Site`                    | Site                | `empresa.com.br` ou `https://...`                                           |
| `Instagram`               | Instagram           | `@perfil` ou o link                                                         |
| `Segmento`                | Segmento            | Texto livre (ex.: Clínica médica)                                           |
| `Porte`                   | Porte               | `MEI`, `ME`, `EPP`, `Médio` ou `Grande` (vazio se não souber)               |
| `Endereço`                | Endereço            | Rua, número, bairro                                                         |
| `Cidade`                  | Cidade              | Texto                                                                       |
| `UF`                      | UF                  | Sigla: `MG`                                                                 |
| `CEP`                     | CEP                 | `38700-000` ou `38700000`                                                   |
| `Origem`                  | Origem              | Ex.: `Prospecção CNPJ` (se vazio, usa a origem escolhida na tela)           |
| `Tags`                    | Tags                | Separadas por vírgula. **Deixe vazio** para não disparar automações por tag |
| `Observações`             | Observações         | Texto livre: CNAE, data de abertura, sinais, mensagem sugerida…             |
| `cf_<chave>`              | Campo personalizado | Uma coluna por campo criado em Configurações › Campos personalizados        |

> Linhas com erro (CNPJ, telefone, UF ou porte inválidos) são apontadas pelo número e as demais
> entram normalmente. Corrija e importe só as que faltaram.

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
