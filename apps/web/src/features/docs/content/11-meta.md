## Meta (Facebook e Instagram)

O menu **Marketing** conversa direto com a API oficial da Meta. Você cria e acompanha anúncios,
publica e agenda posts e recebe os leads do Lead Ads, tudo sem sair do CRM.

### Conectar (uma vez)

Na Meta:

1. **developers.facebook.com › Meus apps › Criar app**, tipo **Empresa**, no portfólio
   **Integradata**. Adicione os produtos **API de Marketing** e **Webhooks**.
2. Em **Configurações do app › Básico**: preencha domínios (`crm.integradata.app.br`,
   `gestao.integradata.app.br`), **Política de Privacidade**
   (`https://gestao.integradata.app.br/privacidade/`) e **Termos**
   (`https://gestao.integradata.app.br/termos/`). Copie a **Chave secreta do app**.
3. Em **business.facebook.com › Configurações › Usuários do sistema**, crie o usuário de sistema
   e atribua a ele, com **controle total**: o **app**, a **conta de anúncios**, a **Página** e o
   **Instagram**.
4. **Gerar token** › escolha o app › validade **Nunca** › marque as permissões:
   `ads_management`, `ads_read`, `business_management`, `pages_show_list`,
   `pages_read_engagement`, `pages_manage_posts`, `pages_manage_metadata`, `pages_manage_ads`,
   `leads_retrieval`, `instagram_basic`, `instagram_content_publish`,
   `instagram_manage_insights`, `read_insights`.
5. O **Instagram** precisa estar ligado à **Página** (no app do Instagram: Editar perfil ›
   Página).

No CRM:

1. [Configurações › Integrações › Meta](/configuracoes?secao=integracoes) › cole o **token** e
   a **chave secreta** › **Conectar**.
2. Escolha a **conta de anúncios** e a **Página** › **Salvar**. O Instagram ligado à Página
   aparece sozinho e a Página é **inscrita** no Lead Ads automaticamente.
3. Confira a lista **Permissões do token** (todas com ✓) e clique em **Sincronizar agora**.
   Depois disso o CRM sincroniza sozinho a cada hora.

### Lead Ads → CRM

1. No app da Meta: **Webhooks** › objeto **Page** › URL de callback e token de verificação
   copiados do card da Meta no CRM › **Verificar e salvar**.
2. Assine o campo **leadgen**.
3. Coloque o app em modo **Ao vivo** (sem isso só chegam leads de teste).
4. Teste em **developers.facebook.com/tools/lead-ads-testing**: escolha a Página **Integradata**,
   um formulário e **Criar lead**. Ele aparece em Contatos com a tag **Meta Ads**.

Cada lead vira **contato + oportunidade + tarefa** pela fonte de captura "Meta Lead Ads" (regras
editáveis em Captura).

### Dashboard

[Marketing › Dashboard](/marketing): investimento, alcance, cliques, leads e custo por lead, **lado
a lado com o resultado real no CRM** (leads, oportunidades, vendas e receita), com **CPL**, **CAC** e
**ROAS real** por campanha.

Para o CRM ligar um lead do site à campanha, use nos anúncios de tráfego os parâmetros de URL:
`utm_source=facebook&utm_medium=paid&utm_campaign={{campaign.name}}&utm_id={{campaign.id}}`.
Nos leads do Lead Ads isso é automático.

### Campanhas

> Passo a passo de cada tipo de campanha: [Como criar campanhas](#como-criar-campanhas).

[Marketing › Campanhas](/marketing/campanhas): lista com os números dos últimos 30 dias, detalhe
com conjuntos e anúncios, **Ativar/Pausar** e **orçamento diário**.

**Nova campanha** abre o assistente em 6 passos, iguais aos do Gerenciador de Anúncios:
**objetivo › conversão › público › orçamento › anúncio › revisão** (com a prévia oficial da Meta).

**1. Objetivo** (os 6 da Meta) e **2. onde a conversão acontece**:

| Objetivo        | Onde a conversão acontece                                                                    |
| --------------- | -------------------------------------------------------------------------------------------- |
| Reconhecimento  | Alcance na região                                                                            |
| Tráfego         | Site, WhatsApp, Messenger, perfil do Instagram, ligações                                     |
| Engajamento     | WhatsApp, Messenger, Direct, visualizações de vídeo, turbinar post, curtidas, site, ligações |
| Leads           | Formulário instantâneo, site (pixel), WhatsApp, Messenger, Direct, ligações                  |
| Promoção do app | Instalações do app (link da loja)                                                            |
| Vendas          | Site (pixel), WhatsApp, Messenger, Direct, ligações                                          |

Em cada destino dá para escolher a **meta de desempenho** (ex.: conversões, cliques, alcance,
ThruPlay) e, no site, o **evento do pixel** (Compra, Lead, Cadastro...). Vendas e Leads no site
precisam do [pixel](/marketing/pixel).

**3. Público:** cidades com raio, idade, gênero, **interesses** (busca oficial da Meta) e
**públicos personalizados** para incluir ou excluir. Com **Público Advantage+** ligado, idade e
interesses viram sugestão; desligado, o anúncio vai só para quem você escolheu (use em remarketing).

**4. Orçamento:** **posicionamentos** Advantage+ (recomendado) ou manuais (Facebook, Instagram,
Messenger, Audience Network, Threads; Messenger exige Facebook e Threads exige Instagram),
orçamento **diário** ou **total do período** (com data de fim) e **limite de custo** opcional.

**5. Anúncio:** imagem única, **carrossel** (2 a 10 imagens) ou **vídeo** (MP4/MOV até 100 MB,
com capa opcional; a Meta processa o vídeo antes de criar o anúncio). No turbinar, escolha o post.

Regras de segurança:

- **Tudo é criado PAUSADO.** Nada é cobrado até você clicar em **Ativar**.
- Orçamento mínimo de R$ 6,00 por dia (no total do período, R$ 6,00 × dias).
- Se alguma etapa der erro, o CRM desfaz o que criou e mostra a mensagem da Meta.
- Catálogo (Advantage+ catálogo) e campanhas de app com SDK continuam no Gerenciador da Meta; as
  métricas aparecem no CRM depois da sincronização.

### Públicos (remarketing)

[Marketing › Públicos](/marketing/publicos): crie públicos na conta de anúncios sem sair do CRM.

| Tipo                   | Quem entra                                                                           |
| ---------------------- | ------------------------------------------------------------------------------------ |
| Interagiu com a Página | Curtiu, comentou, mandou mensagem, clicou... (até 365 dias)                          |
| Interagiu no Instagram | Visitou o perfil, interagiu com post/anúncio, mandou Direct (até 365 dias)           |
| Visitou o site         | Quem disparou o pixel (todas as páginas, uma URL ou um evento; até 180 dias)         |
| Contatos do CRM        | Lista de clientes (opcionalmente só uma tag), enviada **em hash**; opt-out nunca vai |
| Semelhante (lookalike) | Parecidos com outro público, de 1% a 10% do Brasil                                   |

O botão **Anunciar** abre o assistente já com o público incluído. **Sincronizar** traz também os
públicos criados no Gerenciador. A lista do CRM pode ser **reenviada** quando entrarem clientes.
Na primeira vez a Meta pede para aceitar os termos de públicos personalizados (o erro traz o link).

### Pixel e Conversions API

[Marketing › Pixel e conversões](/marketing/pixel):

1. Escolha ou crie o **pixel** da conta de anúncios e cole o código no `<head>` do site.
2. Ligue a **Conversions API**: o CRM avisa a Meta quando um **lead entra** (Lead), chega em
   **Qualificado** (QualifiedLead) e quando a oportunidade é **ganha** (Purchase, com valor).
   Assim as campanhas de Leads e Vendas aprendem com resultado real, não só com cliques.
   Vendas pagas da Kiwify e da Shopify também viram Purchase (veja [Vendas](#vendas)).
3. Para testar, cole o código de **Testar eventos** do Gerenciador de Eventos e clique em
   **Enviar evento de teste**. Apague o código depois.

Só vão dados em hash (SHA-256). Contatos com opt-out (LGPD) nunca são enviados. Os envios saem a
cada minuto e tentam de novo se a Meta falhar.

### Roteiro sugerido para Página nova

1. Publique 3 a 6 posts pelo CRM (apresentação, serviços, prova social).
2. **Engajamento** (curtidas, vídeo ou turbinar) na região, R$ 10 a R$ 20 por dia, por 1 a 2
   semanas.
3. Em **Públicos**, crie "Interagiu com a Página/Instagram – 60 dias".
4. **Leads** ou **Vendas** (WhatsApp, formulário ou site) só para esse público, com o Público
   Advantage+ desligado. Os leads entram no CRM e o follow-up cuida do resto.
5. Com clientes no CRM, crie a **lista do CRM** e um **semelhante 1%** para escalar.

### Prévia do anúncio

No passo **Anúncio** do assistente, a prévia aparece ao lado e muda enquanto você escreve: Feed
do Facebook, Feed do Instagram, Stories e Reels (com vídeo), já com o botão certo do objetivo
(ex.: **Seguir**, **Enviar mensagem**). A foto da Página e do Instagram vem da Meta, mas é
servida pelo próprio CRM.

Na **Revisão**, **Ver prévia oficial da Meta** pede à Meta o anúncio montado com o criativo real
(é opcional). Ela é uma página do Facebook dentro do CRM; se aparecer **sem imagens**, o navegador
está bloqueando conteúdo do Facebook em outros sites (Edge, Brave, Safari, bloqueadores). Use
**Abrir no Facebook**. Se você mudar o anúncio depois, o CRM avisa que a prévia oficial ficou
desatualizada.

### Publicações

[Marketing › Publicações](/marketing/publicacoes): publique agora ou **agende** na Página e no
Instagram.

- Foto única ou **carrossel** (2 a 10 imagens). As imagens viram JPEG automaticamente.
- Instagram: precisa de imagem, proporção de 4:5 a 1,91:1 (1080×1080 ou 1080×1350 servem),
  legenda até 2.200 caracteres.
- O CRM publica no horário agendado (o job roda a cada minuto), nos dois canais.
- Visão em **lista** ou **calendário**; filtros por agendadas, rascunhos, publicadas e com erro.
- Publicadas mostram os links e as **métricas** de cada post.
- Se um canal falhar e o outro não, a publicação fica "Publicada em parte" e dá para tentar de novo.

### Clientes de tráfego

Para gerenciar anúncios de clientes. **Só vira conta de marketing quem você adicionar**; os
outros clientes continuam normais em Empresas.

- **Adicionar:** na empresa, **Gerenciar marketing**, ou em
  [Marketing › Clientes de tráfego](/marketing/clientes) › **Novo cliente**.
- **Conectar:** peça ao cliente para compartilhar a conta de anúncios e a Página com o Business
  Manager da Integradata, dê acesso a esses ativos ao seu System User e marque **Usar o mesmo
  System User da Integradata**. Se o cliente tiver BM próprio, cole o token dele.
- **Trocar de conta:** o seletor no topo das telas de Marketing (dashboard, campanhas,
  publicações, públicos e pixel) mostra só os dados da conta escolhida.
- **Separado da Integradata:** o funil do CRM (ROAS, Conversions API, lista de clientes) é só da
  Integradata. Os leads do **Lead Ads** do cliente **não viram contatos** no CRM: ficam em
  **Leads** na linha do cliente (com exportação CSV) e disparam o webhook
  `marketing.client_lead`, que o n8n pode repassar ao cliente (WhatsApp, e-mail, planilha).
- **Relatório:** **PDF** do período ou **link só leitura** para o cliente acompanhar (sem login;
  `?days=7` a `90`). Trocar o link desativa o anterior.
- **Alertas:** Meta não conectada, sem conta de anúncios, erro ou sincronização atrasada (mais de
  6 h) e campanha ativa sem gasto há 2 dias.
- **Gestão/mês:** soma dos contratos ativos da empresa no CRM.
- **Arquivar** tira o cliente da lista e para a sincronização; os dados ficam guardados.

### Erros comuns

| Mensagem                   | O que fazer                                                        |
| -------------------------- | ------------------------------------------------------------------ |
| Token inválido ou expirou  | Gere outro token do usuário de sistema e use **Trocar token**      |
| Falta permissão            | Gere o token marcando a permissão que aparece sem ✓                |
| A Meta limitou as chamadas | Espere alguns minutos; a sincronização tenta de novo               |
| Imagem fora da proporção   | Use 1080×1080 ou 1080×1350                                         |
| Instagram aparece "—"      | Ligue o Instagram à Página e salve a Página de novo em Integrações |
