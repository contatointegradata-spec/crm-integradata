# Buscar leads com IA

Tela **Buscar leads** (e tools MCP `search_leads` / `import_leads`). Duas fontes:

| Fonte | Custo | Traz | Ao aceitar |
| --- | --- | --- | --- |
| **Base de CNPJ** (Receita) | grátis (só a IA) | razão social, CNAE, porte, abertura, telefone, e-mail | **Cadastrar em Empresas** (sem tag, sem contato) |
| **Google Maps** (Places) | pago por chamada | avaliações, site, Instagram, telefone | **Importar** (contato + empresa + tarefa) |

Na tela há um seletor. Pela API/MCP o campo `source` aceita `auto` (padrão: Google se houver
`GOOGLE_PLACES_API_KEY`, senão CNPJ), `places` ou `cnpj`.

## Fonte 1: base de CNPJ da Receita (ADR-063)

Exemplo: *"clínicas médicas em Patos de Minas com celular"*.

```
pedido ─► 1. Claude interpreta → nicho, cidade/UF, prefixos de CNAE (escolhidos na lista oficial
              enviada com cache de prompt), filtros (celular, e-mail, sem contador, porte,
              abertura, bairro, nome) e limite. Códigos inventados são descartados.
        ─► 2. DuckDB consulta a cópia local (Parquet) só da cidade → segundos, sem custo
        ─► 3. Sinais por empresa: celular (o 9 é incluído: a Receita guarda 8 dígitos),
              e-mail de contador, contato compartilhado (mesmo telefone/e-mail em 3+ empresas
              da cidade = provável contador), DDD de fora, aberta há < 1 ano, MEI, filial
        ─► 4. Ordena pelos sinais (contato direto primeiro) e marca quem já está em Empresas
        ─► 5. Claude dá nota, motivo e primeira mensagem para as 40 melhores (opcional)
        ─► você escolhe ► Cadastrar em Empresas
```

**Cadastrar em Empresas** cria só a empresa (nome fantasia, razão social, CNPJ, porte,
telefone, e-mail, endereço, cidade/UF, segmento, origem "Busca de leads (CNPJ)" e uma nota com
CNAE, abertura, sinais e a mensagem sugerida). **Sem tag, sem contato, sem captura**: nenhuma
automação, webhook ou cadência é disparada; o único registro é a auditoria `company.created`
com `origem: busca-cnpj`. Se o CNPJ já existe em Empresas, só vincula. A importação de contatos
(`/leads/import`) ignora resultados da base de CNPJ.

### A base local

- Fonte: espelho público em Parquet da base aberta da Receita no Hugging Face
  (`CNPJ_DATASET`, uma competência por mês). Consultar direto lá leva minutos (os arquivos não
  são ordenados por cidade), por isso o **worker** baixa uma vez e monta uma cópia enxuta:
  só empresas **ativas**, já com razão social, porte e MEI, ordenada por UF/cidade/CNAE
  (~28,6 milhões de linhas, ~1,6 GB).
- **Primeiro download:** botão **Baixar base de CNPJ** (admin) em Leads › Buscar leads. Baixa
  ~4,5 GB, leva uns 15–20 minutos, mostra o andamento e precisa de ~6 GB livres (confere antes).
  Os arquivos brutos são apagados ao longo da montagem.
- **Atualização:** com `CNPJ_AUTO_UPDATE=true`, o worker confere todo dia às 06:20 UTC (03:20
  de Brasília) se saiu competência nova e troca a base sozinho (a antiga continua valendo até a
  nova ficar pronta).
- Pasta: `CNPJ_DATA_DIR` (no Docker, volume `cnpj`, compartilhado por API e worker). É
  regenerável: fica fora do backup. `current.json` aponta a base em uso e `state.json` guarda o
  andamento.
- Limites do DuckDB: `CNPJ_MEMORY_LIMIT` (1GB) e `CNPJ_THREADS` (2).

Erros comuns: `cnpj_base_missing` (baixe a base), `cnpj_base_syncing` (primeiro download em
andamento), `city_not_found` (com sugestões de cidades parecidas), `needs_detail` (a IA não
achou atividade: detalhe o tipo de negócio).

## Fonte 2: Google Maps

Exemplo: *"clínicas de estética em Patos de Minas que não têm site"*.

```
pedido ─► 1. Claude interpreta → critérios (nicho, cidade/UF, filtros, limite, texto de busca)
        ─► 2. Google Places (New) Text Search → até 60 empresas (cache de 30 dias por consulta)
        ─► 3. Enriquecimento: telefone E.164, celular (provável WhatsApp), site próprio?
              (Instagram, Linktree, iFood etc. não contam), Instagram, "já é meu contato?"
        ─► 4. Filtros: sem site, com telefone, com Instagram, mínimo de avaliações, nota mínima
        ─► 5. Claude dá nota 0-100, motivo e primeira mensagem sugerida (opcional)
        ─► você escolhe ► Importar: contato + empresa + tag origem:busca-ia + tarefa
                          (+ oportunidade, se marcar), pela fonte de captura "busca-ia"
```

## Configurar

1. **Claude:** em console.anthropic.com crie uma API Key e coloque em `ANTHROPIC_API_KEY`.
   O modelo padrão é `claude-opus-5-5` (`LEADS_MODEL`). A interpretação usa esforço baixo e a
   qualificação, médio. Se o modelo recusar por política, a API refaz o pedido sozinha
   (*server-side fallback*).
2. **Google Places:** no Google Cloud:
   - ative a **Places API (New)**;
   - crie uma chave **restrita a essa API** e coloque em `GOOGLE_PLACES_API_KEY`.

   A busca usa `POST https://places.googleapis.com/v1/places:searchText` com *field mask*
   (só os campos usados), `languageCode=pt-BR` e `regionCode=BR`.
3. **Orçamento:** `LEADS_MONTHLY_BUDGET_USD` (padrão US$ 20). O gasto do mês aparece na tela. Ao
   atingir o limite, novas buscas param com aviso. O custo de cada busca é estimado:
   - Google: `LEADS_PLACES_COST_USD` por chamada (confira o preço atual do Google);
   - IA: tokens × preço do modelo.

> Este ambiente de desenvolvimento não alcança a documentação do Google. Na primeira busca real,
> confira se os campos vieram (nome, telefone, site, avaliações). Se o Google recusar algum campo
> do *field mask*, ajuste `FIELD_MASK` em `apps/api/app/modules/leads/places.py`.

## Regras

- Só dados públicos de empresas: API oficial do Google e base aberta da Receita (sem scraping).
- **Nada é enviado aos leads.** A primeira mensagem é sugestão para o vendedor copiar.
- O contato importado recebe base legal **legítimo interesse** (LGPD) e a origem fica registrada
  (tag `origem:busca-ia`, fonte de captura "Busca de leads (IA)", nota com o link do Google Maps).
  Para quem pedir para sair: excluir o contato ou marcar opt-out.
- Importar duas vezes não duplica (idempotência pelo id do Google e dedup por telefone; na base
  de CNPJ, pelo CNPJ).
- A base da Receita traz muito contato de **contador**: os sinais "E-mail de contador" e
  "Contato compartilhado" e o filtro "Ocultar contato de contador" existem para isso.
