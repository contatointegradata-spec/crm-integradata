# Buscar leads com IA

Tela **Buscar leads** (e tools MCP `search_leads` / `import_leads`). Exemplo:
*"clínicas de estética em Patos de Minas que não têm site"*.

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

- Só dados públicos de empresas, pela API oficial (sem scraping).
- **Nada é enviado aos leads.** A primeira mensagem é sugestão para o vendedor copiar.
- O contato importado recebe base legal **legítimo interesse** (LGPD) e a origem fica registrada
  (tag `origem:busca-ia`, fonte de captura "Busca de leads (IA)", nota com o link do Google Maps).
  Para quem pedir para sair: excluir o contato ou marcar opt-out.
- Importar duas vezes não duplica (idempotência pelo id do Google e dedup por telefone).
