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

Objetivos oferecidos (mapeados conforme a documentação da Meta v27.0):

| No CRM | Campanha | Conjunto (otimização / destino) | Botão |
|---|---|---|---|
| Receber mensagens no WhatsApp | `OUTCOME_ENGAGEMENT` | `CONVERSATIONS` / `WHATSAPP` (+ `promoted_object.page_id`) | Enviar mensagem |
| Gerar cadastros (leads) | `OUTCOME_LEADS` | `LEAD_GENERATION` / `ON_AD` (+ Página) | Cadastre-se (formulário da Página) |
| Levar pessoas ao site | `OUTCOME_TRAFFIC` | `LINK_CLICKS` / `WEBSITE` | Saiba mais, Fale conosco... |
| Ser conhecido na região | `OUTCOME_AWARENESS` | `REACH` | Saiba mais |
| Ganhar seguidores na Página | `OUTCOME_ENGAGEMENT` | `PAGE_LIKES` / `ON_PAGE` (só Facebook) | Curtir Página |
| Impulsionar uma publicação | `OUTCOME_ENGAGEMENT` | `POST_ENGAGEMENT` / `ON_POST` (`object_story_id` do post já publicado) | — |
| Mensagens no Messenger | `OUTCOME_ENGAGEMENT` | `CONVERSATIONS` / `MESSENGER` (só Facebook) | Enviar mensagem |
| Mensagens no Direct do Instagram | `OUTCOME_ENGAGEMENT` | `CONVERSATIONS` / `INSTAGRAM_DIRECT` (só Instagram) | Enviar mensagem |
| Visitas ao perfil do Instagram | `OUTCOME_TRAFFIC` | `VISIT_INSTAGRAM_PROFILE` / `INSTAGRAM_PROFILE` (só Instagram) | Ver perfil |

Objetivos que dependem de pixel, catálogo, app ou vídeo (vendas, conversões no site, instalações,
visualizações de vídeo) ficam no Gerenciador de Anúncios da Meta; as métricas deles aparecem no
dashboard do CRM do mesmo jeito.

Regras do CRM:
- **Tudo nasce PAUSADO** (campanha, conjunto e anúncio). Nada é cobrado até clicar em **Ativar**.
- Orçamento diário no conjunto, em centavos da moeda da conta (R$ 20,00 → `2000`), mínimo R$ 6,00.
- Público: cidades com raio (busca oficial da Meta) ou Brasil; **Público Advantage+ ligado**
  (desde a v23 a Meta exige informar `advantage_audience`), com a idade como sugestão.
- Facebook + Instagram juntos = posicionamentos Advantage+; só um = posicionamento manual. Objetivos
  de uma rede só (Página, Messenger, Direct, perfil) fixam a plataforma.
- Com o Instagram vinculado, o anúncio sai com `instagram_user_id` (aparece como @ da empresa).
- Se qualquer etapa falhar, o CRM apaga o que já criou e mostra a mensagem da Meta em português.
- **Ver prévia da Meta** usa o `generatepreviews` oficial (feed do Facebook e do Instagram).
- A Meta permite mudar o orçamento de um conjunto **4 vezes por hora**; o CRM avisa.

## 7. Publicações

- Imagens enviadas viram **JPEG** (exigência do Instagram), no máximo 2048 px, e ficam em
  `MEDIA_DIR` (volume `media` no Docker). A Meta baixa a imagem da URL pública
  `/api/v1/media/{token}.jpg` (token aleatório).
- Instagram: precisa de imagem; proporção de **4:5 a 1,91:1**; legenda até **2.200** caracteres;
  limite da Meta de **100 posts por 24 h** por conta; 2 a 10 imagens = carrossel.
- **Agendamento:** o Instagram não agenda pela API, então o **worker do CRM** publica no horário
  (job `publish_posts`, a cada minuto), nos dois canais.
- Se um canal falhar e o outro não, a publicação fica "Publicada em parte" e dá para tentar de novo.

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
