## O que é o CRM Integradata

O CRM é o lugar único dos clientes, leads, vendas, contratos e marketing da Integradata. Ele foi
feito só para a empresa: não tem cadastro público nem planos, e todo acesso exige login.

O que dá para fazer, em resumo:

| Área                                          | Para quê                                                                                |
| --------------------------------------------- | --------------------------------------------------------------------------------------- |
| [Hoje](/)                                     | Números do dia, tarefas, agenda do Google e alertas                                     |
| [Contatos](/contatos) e [Empresas](/empresas) | Cadastro, histórico (timeline), tags, campos personalizados, LGPD                       |
| [Pipeline](/pipeline)                         | Oportunidades em kanban, lista e previsão de vendas                                     |
| [Contratos](/contratos)                       | Contratos com modelo, PDF, parcelas, MRR e alertas de vencimento                        |
| [Tarefas](/tarefas)                           | Ligações, reuniões, follow-ups com prazo e recorrência                                  |
| [Captura](/captura)                           | Leads do site, do n8n e dos formulários entram sozinhos                                 |
| [Marketing](/marketing)                       | Anúncios e publicações da Meta (Facebook e Instagram) com o resultado real no CRM       |
| [Automações](/automacoes)                     | "Quando acontecer X, faça Y"                                                            |
| [Leads](/leads)                               | Busca de empresas com IA e follow-up automático pelo WhatsApp                           |
| [Relatórios](/relatorios)                     | Conversão, origem dos leads, pipeline e receita                                         |
| [Configurações](/configuracoes)               | Tags, campos, pipelines, serviços, modelos, API Keys, webhooks, integrações e auditoria |

## Primeiros passos

1. **Entre** com seu e-mail e senha. Troque a senha em **menu do usuário (canto superior direito) ›
   Trocar senha**.
2. **Conecte as integrações** em [Configurações › Integrações](/configuracoes?secao=integracoes):
   Google Agenda e Meta. Os passos estão nas seções [Google Agenda](#google-agenda) e
   [Meta](#meta-facebook-e-instagram) desta documentação.
3. **Revise os pipelines** em Configurações › Pipelines e etapas. Já vêm dois: _Prospecção
   (outbound)_ e _Projetos/Vendas_.
4. **Cadastre os serviços** em Configurações › Serviços. A IA do WhatsApp usa esse catálogo para
   responder.
5. **Crie as fontes de captura** em [Captura](/captura) para o site e o n8n.

## Atalhos de teclado

| Atalho                                                           | O que faz                                                                                                                                       |
| ---------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `Ctrl/⌘ + K`                                                     | Paleta de comandos: busca contatos, empresas, tarefas e páginas                                                                                 |
| `/`                                                              | Buscar                                                                                                                                          |
| `N`                                                              | Criar novo registro (contato, empresa, tarefa, oportunidade)                                                                                    |
| `[`                                                              | Recolher ou expandir o menu lateral                                                                                                             |
| `?`                                                              | Mostra todos os atalhos                                                                                                                         |
| `Esc`                                                            | Fecha janelas ou cancela uma edição                                                                                                             |
| `G` e depois `H` `C` `E` `P` `O` `T` `A` `M` `U` `L` `R` `S` `D` | Vai para Hoje, Contatos, Empresas, Pipeline, Contratos, Tarefas, Captura, Marketing, Automações, Leads, Relatórios, Configurações, Documentação |

## Usuários e permissões

- **Administrador**: tudo, inclusive integrações, API Keys, log de auditoria, criar campanhas e
  conectar contas.
- **Membro**: usa o dia a dia (contatos, pipeline, tarefas, publicações), sem mexer em integrações.

Novos usuários são criados pelo servidor: `make create-admin email=... name="..."`. A senha tem no
mínimo 10 caracteres. Depois de várias tentativas erradas o login fica bloqueado por alguns minutos.
