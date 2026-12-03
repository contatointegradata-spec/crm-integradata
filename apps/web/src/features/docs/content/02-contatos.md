## Contatos

Pessoas com quem a Integradata fala: leads, prospects, clientes, ex-clientes e parceiros.

- **Novo contato**: botão no topo da lista ou tecla `N`. Basta o nome e um e-mail ou telefone.
- **Vários e-mails e telefones**, com a marca **WhatsApp** (abre a conversa no `wa.me` com um
  clique). O telefone é guardado no padrão internacional (+55...), venha como vier.
- **Status**: Lead, Prospect, Cliente, Ex-cliente, Parceiro. Use os filtros no topo da lista.
- **Responsável**, **empresa** (vincula ou cria pelo nome) e **tags**.
- **LGPD**: base legal, consentimento (opt-in/opt-out) com data. Quem está em **opt-out** não
  recebe follow-up nem prospecção automática.
- **Edição inline**: clique no campo, `Enter` salva, `Esc` cancela.

### Lista

- Busca sem acento por nome, e-mail, telefone, CNPJ e cidade.
- Filtros ficam na URL (dá para mandar o link) e viram **Visões salvas**.
- Seleção em massa: aplicar tag, mudar status ou excluir (com **desfazer**).
- Clique numa linha para abrir o **painel lateral** sem sair da lista.

### Timeline

Tudo o que aconteceu com o contato, em ordem: notas, ligações, reuniões, e-mails, mensagens do
WhatsApp (enviadas e recebidas pelos fluxos do n8n), mudanças de etapa, capturas e follow-ups. A
timeline da empresa junta a de todos os contatos dela.

## Empresas

Razão social, nome fantasia, **CNPJ validado** (inclusive o novo alfanumérico), segmento, endereço
com CEP e UF, site e contatos vinculados.

## Importar e exportar (CSV)

1. **Contatos › Importar**: envie o CSV (planilha do Excel salva como CSV).
2. **Mapeie as colunas** (o CRM sugere sozinho quando o nome bate).
3. Veja a **pré-visualização** com os erros linha a linha e escolha o que fazer com duplicados:
   pular ou atualizar.
4. **Exportar** gera um CSV pronto para abrir no Excel, respeitando os filtros da lista.

## Duplicados

**Contatos › Duplicados** (e Empresas › Duplicadas) encontra registros com o mesmo e-mail,
telefone, CNPJ ou nome parecido. Escolha o registro que fica e clique em **Mesclar**: telefones,
e-mails, tags, timeline e oportunidades passam para ele.

## Tags e campos personalizados

- **Configurações › Tags**: crie e pinte as tags. Algumas têm uso especial:
  - **Prospectar**: com a automação certa, dispara a mensagem de prospecção no WhatsApp (veja
    [WhatsApp e n8n](#whatsapp-e-n8n)).
  - **Meta Ads**, **WhatsApp**, `origem:busca-ia`: colocadas automaticamente para mostrar de onde
    o contato veio.
- **Configurações › Campos personalizados**: texto, número, moeda, data, lista, multisseleção,
  sim/não e URL, para contatos, empresas ou oportunidades.
