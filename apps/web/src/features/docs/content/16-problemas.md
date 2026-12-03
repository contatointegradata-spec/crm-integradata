## Problemas comuns

| Sintoma                                              | Causa provável                                             | O que fazer                                                                      |
| ---------------------------------------------------- | ---------------------------------------------------------- | -------------------------------------------------------------------------------- |
| Lead do site não aparece                             | Token da fonte errado ou fonte desativada                  | Veja o log em [Captura](/captura); gere outro token e atualize o n8n             |
| Fluxo do n8n dá 401                                  | API Key revogada ou errada                                 | Crie outra em Configurações › API Keys e atualize a credencial `crm-integradata` |
| Fluxo do n8n recusa o evento (assinatura)            | Segredo do webhook mudou                                   | Copie o segredo novo para o nó "Calcular Assinatura"                             |
| Follow-up não sai                                    | Fora do horário comercial, limite do dia ou lead respondeu | Veja a **Fila** em Leads › Follow-up                                             |
| IA não oferece horários                              | Google Agenda desconectado                                 | Reconecte em Configurações › Integrações                                         |
| Google desconecta toda semana                        | App do Google em modo "Teste"                              | Publique o app na tela de permissão OAuth                                        |
| Lead do Lead Ads não chega                           | App da Meta em desenvolvimento ou Página não inscrita      | Modo **Ao vivo** no app; salve a Página de novo em Integrações                   |
| Post do Instagram falha                              | Imagem fora da proporção ou Instagram não ligado           | Use 1080×1080/1080×1350; ligue o Instagram à Página                              |
| Campanha não gasta                                   | Criada pausada                                             | Abra a campanha e clique em **Ativar**                                           |
| "A Meta só deixa mudar o orçamento 4 vezes por hora" | Limite da Meta                                             | Espere e tente de novo                                                           |
| Busca de leads desligada                             | Falta `GOOGLE_PLACES_API_KEY`                              | Configure a chave (API paga) no `.env`                                           |
| Mudei o `.env` e nada mudou                          | `restart` não relê o arquivo                               | `docker compose up -d --force-recreate api worker`                               |
| Página em branco depois de um deploy                 | Aba antiga                                                 | Recarregue (o CRM tenta sozinho)                                                 |
