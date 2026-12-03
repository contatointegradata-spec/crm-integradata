# Marketing com a Meta (Facebook e Instagram)

O menu **Marketing** do CRM conversa direto com as APIs oficiais da Meta (Graph/Marketing API
**v27.0**, a versão atual em 02/12/2026):

| Tela | O que faz | APIs da Meta |
|---|---|---|
| **Dashboard** | Investimento, alcance, cliques, leads e custo por lead, **ao lado do resultado real no CRM** (leads, oportunidades, vendas, receita → CPL, CAC e ROAS por campanha) | Ads Insights (`/act_{id}/insights`, nível campanha, por dia) |
| **Campanhas** | Lista com números de 30 dias, detalhe com conjuntos e anúncios, **ativar/pausar**, **orçamento diário**, **assistente "Nova campanha"** (sempre criada pausada) | `/act_{id}/campaigns`, `/adsets`, `/adcreatives`, `/ads`, `/adimages`, `/generatepreviews`, `/search?type=adgeolocation` |
| **Publicações** | Publicar agora ou agendar na Página e no Instagram (foto ou carrossel), calendário, métricas de cada post | `/{page}/photos`, `/{page}/feed`, `/{ig}/media`, `/{ig}/media_publish`, `/{ig-media}/insights` |
| **Lead Ads → CRM** | Cada cadastro dos formulários instantâneos vira contato + oportunidade + tarefa | Webhook `leadgen` da Página + `GET /{leadgen_id}` |

> Por que não OAuth "Login com Facebook"? O CRM é **de uso exclusivo da Integradata**: só gerencia
> as contas da própria empresa. Nesse caso a Meta libera as permissões no nível *standard* (sem
> App Review) e o jeito recomendado para servidores é um **System User** do Business Manager, com
> token que não depende do login de ninguém (ADR-036).

## 1. Criar o app na Meta (uma vez)

1. Acesse **developers.facebook.com › Meus apps › Criar app**, tipo **Empresa (Business)**, ligado ao
   Business Manager da Integradata.
2. No painel do app, adicione os produtos **Marketing API**, **Instagram** (configuração com login do
   Facebook) e **Webhooks**.
3. Em **Configurações do app › Básico**, copie a **Chave secreta do app (App Secret)**.
4. (Recomendado) Em **Configurações do app › Avançado**, ative **"Exigir prova de chave secreta"**:
   o CRM já envia `appsecret_proof` em todas as chamadas.

## 2. System User e token (uma vez)

1. Em **business.facebook.com › Configurações do negócio › Usuários › Usuários do sistema**, crie um
   usuário do sistema **Administrador** (ex.: "CRM Integradata").
2. **Atribuir ativos** a ele, com controle total: a **conta de anúncios**, a **Página** do Facebook e a
   **conta do Instagram**. Em **Apps**, adicione o app criado acima.
3. **Gerar novo token** → escolha o app → validade **Nunca** → marque as permissões:
   `ads_management`, `ads_read`, `business_management`, `pages_show_list`, `pages_read_engagement`,
   `pages_manage_posts`, `pages_manage_metadata`, `pages_manage_ads`, `leads_retrieval`,
   `instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`, `read_insights`.
4. Copie o token (ele só aparece uma vez).

## 3. Conectar no CRM

1. **Configurações › Integrações › Meta**: cole o **token** e o **App Secret** → **Conectar**.
   Os dois ficam criptografados no banco (Fernet, `ENCRYPTION_KEY`) e nunca voltam para a tela.
2. Escolha a **conta de anúncios** e a **Página** (o Instagram ligado a ela vem junto) → **Salvar**.
   O CRM inscreve o app no campo `leadgen` da Página automaticamente.
3. A lista **Permissões do token** mostra o que faltou marcar. Para corrigir, gere outro token
   (passo 2.3) e use **Trocar token**.
4. Clique em **Sincronizar agora**. Depois disso o worker sincroniza **a cada hora**.

## 4. Lead Ads → CRM (webhook)

1. No app da Meta: **Webhooks › Page › Assinar este objeto**.
   - **URL de retorno:** `https://crm.integradata.app.br/api/v1/marketing/meta/webhook`
   - **Token de verificação:** o que aparece em Integrações › Meta.
2. Assine o campo **`leadgen`**.
3. Teste com a **Ferramenta de teste de anúncios de cadastro** da Meta: o lead deve aparecer em
   **Captura** (fonte "Meta Lead Ads"), como contato, oportunidade e tarefa.

O CRM confere a assinatura `X-Hub-Signature-256` (HMAC do corpo com o App Secret) e ignora repetições
pelo `leadgen_id` (a Meta reenvia por até 36 h se não receber 200).

## 5. Atribuição: ligar cada lead à campanha

- **Lead Ads:** automático (o CRM grava `utm_id` = id da campanha).
- **Site / formulários do CRM / WhatsApp do site:** nos anúncios de tráfego, use nos
  **Parâmetros de URL** do anúncio:
  `utm_source=facebook&utm_medium=paid&utm_campaign={{campaign.name}}&utm_id={{campaign.id}}`.
  O formulário embutível e o webhook de captura já guardam as UTMs.
- Com isso o Dashboard mostra, por campanha: leads no CRM, vendas, receita e **ROAS real**.

## 6. Criar campanha pelo assistente

O catálogo fica em `apps/api/app/modules/marketing/goals.py` (`GOALS`, exposto em
`GET /marketing/goals`) e segue o modelo ODAX da Marketing API v27.0:

- **Objetivo** (campanha): `OUTCOME_AWARENESS`, `OUTCOME_TRAFFIC`, `OUTCOME_ENGAGEMENT`,
  `OUTCOME_LEADS`, `OUTCOME_APP_PROMOTION`, `OUTCOME_SALES`.
- **Local da conversão** (conjunto `destination_type`): `WEBSITE`, `WHATSAPP`, `MESSENGER`,
  `INSTAGRAM_DIRECT`, `INSTAGRAM_PROFILE`, `PHONE_CALL`, `ON_AD` (formulário), `ON_POST`,
  `ON_PAGE`, `ON_VIDEO`, `APP`.
- **Meta de desempenho** (`optimization_goal`): a primeira da lista de cada destino é o padrão
  (ex.: `OFFSITE_CONVERSIONS`, `CONVERSATIONS`, `LEAD_GENERATION`, `LINK_CLICKS`, `REACH`,
  `THRUPLAY`, `QUALITY_CALL`, `APP_INSTALLS`).
- **`promoted_object`**: `page_id` (mensagens, formulário, ligações, Página), `pixel_id` +
  `custom_event_type` (site com conversão), `application_id` + `object_store_url` (app).

| Chave (`goal`) | Objetivo | Destino / otimização padrão | Precisa de |
|---|---|---|---|
| `awareness` | Reconhecimento | — / `REACH` | link |
| `traffic`, `traffic_whatsapp`, `traffic_messenger`, `instagram_profile`, `traffic_calls` | Tráfego | `WEBSITE` / `LINK_CLICKS`, `WHATSAPP`, `MESSENGER`, `INSTAGRAM_PROFILE`, `PHONE_CALL` | link / Página / IG / telefone |
| `whatsapp`, `messenger`, `instagram_direct` | Engajamento | `CONVERSATIONS` | Página (IG no Direct) |
| `video_views` | Engajamento | `ON_VIDEO` / `THRUPLAY` | vídeo |
| `post_engagement` | Engajamento | `ON_POST` / `POST_ENGAGEMENT` (`object_story_id`) | post publicado |
| `page_likes` | Engajamento | `ON_PAGE` / `PAGE_LIKES` (só Facebook) | Página |
| `engagement_website`, `engagement_calls` | Engajamento | `WEBSITE`, `PHONE_CALL` | link / telefone |
| `leads`, `leads_website`, `leads_whatsapp`, `leads_messenger`, `leads_instagram`, `leads_calls` | Leads | `ON_AD` / `LEAD_GENERATION`, `WEBSITE` / `OFFSITE_CONVERSIONS`, mensagens, ligações | formulário / pixel / Página / telefone |
| `app_installs` | Promoção do app | `APP_INSTALLS` | app_id + link da loja |
| `sales_website`, `sales_whatsapp`, `sales_messenger`, `sales_instagram`, `sales_calls` | Vendas | `WEBSITE` / `OFFSITE_CONVERSIONS` (evento `PURCHASE`), mensagens, ligações | pixel / Página / telefone |

Regras do CRM:
- **Tudo nasce PAUSADO** (campanha, conjunto e anúncio). Nada é cobrado até clicar em **Ativar**.
- Orçamento **diário** (`daily_budget`) ou **total** (`lifetime_budget` + `end_time`), em centavos
  da moeda da conta, mínimo R$ 6,00 por dia. Limite de custo opcional = `COST_CAP` + `bid_amount`.
- Público: cidades com raio ou Brasil, gênero, interesses (`flexible_spec`, busca em
  `GET /marketing/interests`), `custom_audiences` e `excluded_custom_audiences`.
  `targeting_automation.advantage_audience` = 1 (idade como `age_range` sugerido) ou 0 (exato).
- Posicionamentos: Advantage+ (sem `publisher_platforms`) ou manual (`facebook`, `instagram`,
  `messenger`, `audience_network`, `threads`; Messenger exige Facebook, Threads exige Instagram).
- Criativo: `link_data` (imagem), `child_attachments` (carrossel 2–10) ou `video_data`; o vídeo é
  enviado por `act_/advideos` com `file_url` (URL pública do CRM) e o CRM espera ficar `ready`.
  Capa: a imagem escolhida ou a miniatura gerada pela Meta.
- Com o Instagram vinculado e o anúncio rodando no IG/Threads, vai `instagram_user_id`.
- Se qualquer etapa falhar, o CRM apaga o que já criou e mostra a mensagem da Meta em português.
- **Ver prévia da Meta** usa o `generatepreviews` oficial (feed, e Reels/Stories para vídeo).
- A Meta permite mudar o orçamento de um conjunto **4 vezes por hora**; o CRM avisa.

> As combinações seguem a documentação oficial, mas a Meta muda regras entre versões. Se um destino
> recusar (erro na criação), nada fica criado: anote a mensagem e ajuste em `goals.py`.

## 6.1 Pixel e Conversions API

- `GET/POST /marketing/pixels` lista/cria pixels da conta (`act_/adspixels`); `PUT /marketing/pixel`
  escolhe o pixel e liga a CAPI. Trocar a conta de anúncios limpa o pixel e desliga a CAPI.
- Eventos (`app/modules/marketing/capi.py`): `lead.captured` → `Lead`, `lead.qualified` →
  `QualifiedLead`, oportunidade ganha → `Purchase` (`value`, `currency` BRL). O `emit_event` grava
  na fila `meta_capi_events` com `event_id` único (`crm:...`, deduplicação); o job `send_capi`
  (worker, a cada minuto) envia em lotes de 100 para `/{pixel}/events` com
  `action_source=system_generated`.
- `user_data` em SHA-256: `em`, `ph`, `fn`, `ln`, `ct`, `st`, `country`, `external_id`; leads do
  Lead Ads levam `lead_id`. Contatos com `opt_out` nunca entram.
- Falha → nova tentativa com espera de 2^n minutos; após 8 tentativas fica `failed`.
- `capi_test_code` (opcional) manda os eventos para "Testar eventos"; `POST /marketing/pixel/test`
  envia um evento de teste.

## 6.2 Públicos personalizados

`app/modules/marketing/audiences.py`, tela **Marketing › Públicos**:
- Engajamento: `subtype=ENGAGEMENT` com `rule` (`event_sources` `page`, `ig_business` ou `pixel`,
  `retention_seconds`); Página/IG até 365 dias, site até 180.
- Lista do CRM: `subtype=CUSTOM`, `customer_file_source=USER_PROVIDED_ONLY`, upload em
  `/{audience}/users` com schema `EMAIL, PHONE, FN, LN, CT, ST, COUNTRY, EXTERN_ID` em hash e
  sessão em lotes. Filtro opcional por tag; excluídos e opt-out ficam de fora.
- Semelhante: `subtype=LOOKALIKE`, `lookalike_spec {type: similarity, country: BR, ratio}`.
- A primeira lista de clientes exige aceitar os termos de públicos personalizados na conta
  (o erro da Meta traz o link). Permissão necessária: `ads_management`.

## 7. Publicações

- Imagens enviadas viram **JPEG** (exigência do Instagram), no máximo 2048 px, e ficam em
  `MEDIA_DIR` (volume `media` no Docker). A Meta baixa a imagem da URL pública
  `/api/v1/media/{token}.jpg` (token aleatório).
- Instagram: precisa de imagem; proporção de **4:5 a 1,91:1**; legenda até **2.200** caracteres;
  limite da Meta de **100 posts por 24 h** por conta; 2 a 10 imagens = carrossel.
- **Agendamento:** o Instagram não agenda pela API, então o **worker do CRM** publica no horário
  (job `publish_posts`, a cada minuto), nos dois canais.
- Se um canal falhar e o outro não, a publicação fica "Publicada em parte" e dá para tentar de novo.

## 8. Clientes de tráfego (várias contas)

Cada cliente adicionado vira uma **conta de marketing** (`marketing_accounts`) com a própria
conexão Meta. A Integradata é a conta da casa (`is_house`).

- **Escopo:** o front manda o header `X-Marketing-Account` (id; vazio = Integradata) em toda
  chamada `/marketing/*`. O router guarda a conta num `ContextVar` (`marketing/accounts.py`) e
  `get_connection` devolve a conexão dela. Campanhas e métricas são filtradas pela conta de
  anúncios da conexão; publicações, mídia e eventos de lead por `account_id`.
- **Só da casa:** Conversions API, lista de clientes do CRM e atribuição/ROAS (409 `house_only`
  para clientes).
- **Conectar:** com `use_house_token` o CRM reaproveita o token e o App Secret da Integradata (o
  cliente compartilha os ativos com o BM da agência). Senão, cole o token do BM do cliente.
- **Webhook:** um único endpoint. O roteamento é pelo `page_id` da entrada; a assinatura vale com
  qualquer App Secret cadastrado. Leads de clientes não viram contatos: ficam em
  `meta_lead_events.data` e geram o evento `marketing.client_lead`.
- **Worker:** `sync_meta` roda conta por conta (arquivadas ficam de fora).
- **Relatório:** `GET /marketing/accounts/{id}/report.pdf` e o link público
  `/api/v1/marketing/report/{token}?days=30` (noindex, sem dados do CRM).
- **Visão geral:** `GET /marketing/accounts?date_from=&date_to=` com investimento, leads, alertas
  e a gestão/mês (contratos ativos da empresa).

## Limites e erros comuns

| Mensagem | O que fazer |
|---|---|
| Token inválido ou expirou (código 190) | Gere outro token do System User e use **Trocar token** |
| Falta permissão (10 / 200-299) | Gere o token marcando a permissão que aparece como faltando |
| A Meta limitou as chamadas (4, 17, 613, 80000+) | Espere alguns minutos; a sincronização horária tenta de novo |
| Imagem fora da proporção | Recorte entre 4:5 e 1,91:1 (1080×1080 serve para tudo) |

Nível de acesso: com o acesso *standard* da Marketing API ("Limited access") os limites de taxa são
menores, mas suficientes para o volume da Integradata. Depois de 500 chamadas em 15 dias com menos de
15% de erro, dá para pedir o **Full access** no painel do app (opcional).
