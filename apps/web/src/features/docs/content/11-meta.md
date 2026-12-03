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

[Marketing › Campanhas](/marketing/campanhas): lista com os números dos últimos 30 dias, detalhe
com conjuntos e anúncios, **Ativar/Pausar** e **orçamento diário**.

**Nova campanha** abre o assistente em 5 passos: objetivo › público › orçamento › anúncio ›
revisão (com a **prévia oficial da Meta**). Objetivos disponíveis:

| Objetivo no CRM                    | Onde roda            | Bom para                                                                     |
| ---------------------------------- | -------------------- | ---------------------------------------------------------------------------- |
| Receber mensagens no WhatsApp      | Facebook e Instagram | Serviço local: o anúncio abre conversa no WhatsApp (a IA do fluxo 02 atende) |
| Gerar cadastros (leads)            | Facebook e Instagram | Formulário instantâneo; cada lead entra no CRM                               |
| Levar pessoas ao site              | Facebook e Instagram | Landing page com formulário do CRM                                           |
| Ser conhecido na região            | Facebook e Instagram | Alcance máximo pelo menor custo                                              |
| **Ganhar seguidores na Página**    | Só Facebook          | Página nova ganhar curtidas e prova social                                   |
| **Turbinar uma publicação**        | Facebook e Instagram | Mais alcance e engajamento num post já publicado pelo CRM                    |
| **Receber mensagens no Messenger** | Só Facebook          | Conversa no Messenger da Página                                              |
| **Receber mensagens no Direct**    | Só Instagram         | Conversa no Direct do Instagram                                              |
| **Visitas ao perfil do Instagram** | Só Instagram         | Levar gente ao perfil para seguir                                            |

Regras de segurança:

- **Tudo é criado PAUSADO.** Nada é cobrado até você clicar em **Ativar**.
- Orçamento mínimo de R$ 6,00 por dia. A Meta só deixa mudar o orçamento de um conjunto 4 vezes por
  hora.
- Público: cidades com raio em km (ou Brasil inteiro) e faixa de idade como sugestão (Público
  Advantage+ da Meta).
- Se alguma etapa der erro, o CRM desfaz o que criou e mostra a mensagem da Meta.
- Objetivos que pedem vídeo, pixel de vendas ou app ficam para o Gerenciador de Anúncios da Meta.
  As campanhas criadas lá também aparecem no CRM depois da sincronização.

### Roteiro sugerido para Página nova

1. Publique 3 a 6 posts pelo CRM (apresentação, serviços, prova social) para a Página não estar
   vazia.
2. Campanha **Ganhar seguidores na Página**, R$ 10 a R$ 20 por dia, região de atuação, por 5 a 7
   dias.
3. **Turbine** o post que mais engajou.
4. Em seguida, **WhatsApp** ou **Cadastros** para gerar oportunidades: os leads entram no CRM e o
   follow-up cuida do resto.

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

### Erros comuns

| Mensagem                   | O que fazer                                                        |
| -------------------------- | ------------------------------------------------------------------ |
| Token inválido ou expirou  | Gere outro token do usuário de sistema e use **Trocar token**      |
| Falta permissão            | Gere o token marcando a permissão que aparece sem ✓                |
| A Meta limitou as chamadas | Espere alguns minutos; a sincronização tenta de novo               |
| Imagem fora da proporção   | Use 1080×1080 ou 1080×1350                                         |
| Instagram aparece "—"      | Ligue o Instagram à Página e salve a Página de novo em Integrações |
