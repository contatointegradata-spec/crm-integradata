import {
  BookOpen,
  Bot,
  Briefcase,
  Crosshair,
  Building2,
  CalendarDays,
  LayoutDashboard,
  Megaphone,
  Search,
  Target,
  ChartColumn,
  ShoppingBag,
  FileSignature,
  Inbox,
  ListChecks,
  MessageCircle,
  Settings,
  Sparkles,
  SquareKanban,
  Sun,
  Users,
  Workflow,
} from 'lucide-vue-next'

/**
 * Itens do menu lateral. `hotkey` é a segunda tecla do atalho "G + tecla".
 * `phase` indica em que fase do plano o módulo fica funcional, e `planned`
 * alimenta a tela "em andamento" enquanto isso.
 */
export const NAV_ITEMS = [
  {
    name: 'today',
    path: '/',
    label: 'Hoje',
    icon: Sun,
    hotkey: 'h',
    phase: 1,
  },
  {
    name: 'contacts',
    path: '/contatos',
    label: 'Contatos',
    icon: Users,
    hotkey: 'c',
    phase: 1,
    description: 'Pessoas, status de relacionamento, tags, consentimento LGPD e timeline.',
    planned: [
      'Cadastro com e-mails e telefones múltiplos (flag WhatsApp)',
      'Edição inline e painel lateral',
      'Importar/exportar CSV e deduplicação',
      'Timeline unificada',
    ],
  },
  {
    name: 'companies',
    path: '/empresas',
    label: 'Empresas',
    icon: Building2,
    hotkey: 'e',
    phase: 1,
    description: 'Razão social, CNPJ, segmento, endereço e contatos vinculados.',
    planned: ['Validação de CNPJ', 'Campos personalizados', 'Mesclar duplicados'],
  },
  {
    name: 'pipeline',
    path: '/pipeline',
    label: 'Pipeline',
    icon: SquareKanban,
    hotkey: 'p',
    phase: 2,
    description: 'Oportunidades em kanban, lista e previsão ponderada.',
    planned: [
      'Kanban com arrastar e soltar',
      'Etapas configuráveis e múltiplos pipelines',
      'Forecast e MRR',
    ],
  },
  {
    name: 'contracts',
    path: '/contratos',
    label: 'Contratos',
    icon: FileSignature,
    hotkey: 'o',
    phase: 2,
    description: 'Templates com variáveis, PDF, vigência, renovação e parcelas.',
    planned: [
      'Gerar contrato a partir de oportunidade ganha',
      'PDF para download',
      'Alertas de vencimento e reajuste',
    ],
  },
  {
    name: 'tasks',
    path: '/tarefas',
    label: 'Tarefas',
    icon: ListChecks,
    hotkey: 't',
    phase: 1,
    description: 'Tarefas, ligações, reuniões e follow-ups vinculados aos registros.',
    planned: ['Prazos, prioridade e recorrência', 'Visão "Hoje"'],
  },
  {
    name: 'capture',
    path: '/captura',
    label: 'Captura',
    icon: Inbox,
    hotkey: 'a',
    phase: 3,
    description: 'Leads do site e do n8n entram sozinhos: contato, oportunidade e tarefa.',
  },
  {
    // Grupo com submenu: o item pai só abre/fecha; as páginas são os `children`.
    name: 'marketing',
    path: '/marketing',
    label: 'Marketing',
    icon: Megaphone,
    hotkey: 'm',
    phase: 3,
    description: 'Anúncios e publicações da Meta (Facebook e Instagram) com o resultado no CRM.',
    children: [
      {
        name: 'marketing-dashboard',
        path: '/marketing',
        exact: true,
        label: 'Dashboard',
        icon: LayoutDashboard,
      },
      {
        name: 'marketing-campaigns',
        path: '/marketing/campanhas',
        label: 'Campanhas',
        icon: Target,
        phase: 3,
        description: 'Criar, pausar e acompanhar campanhas sem abrir o Gerenciador de Anúncios.',
      },
      {
        name: 'marketing-posts',
        path: '/marketing/publicacoes',
        label: 'Publicações',
        icon: CalendarDays,
        phase: 3,
        description: 'Publicar e agendar no Facebook e no Instagram, com as métricas de cada post.',
      },
      {
        name: 'marketing-audiences',
        path: '/marketing/publicos',
        label: 'Públicos',
        icon: Users,
        phase: 5,
        description: 'Públicos de remarketing: quem interagiu, visitou o site ou já é contato.',
      },
      {
        name: 'marketing-pixel',
        path: '/marketing/pixel',
        label: 'Pixel e conversões',
        icon: Crosshair,
        phase: 5,
        description: 'Pixel do site e Conversions API: leads e vendas do CRM contam na Meta.',
      },
      {
        name: 'marketing-clients',
        path: '/marketing/clientes',
        label: 'Clientes de tráfego',
        icon: Briefcase,
        phase: 5,
        description: 'Contas dos clientes que você gerencia: números, alertas e relatório.',
      },
    ],
  },
  {
    name: 'automations',
    path: '/automacoes',
    label: 'Automações',
    icon: Workflow,
    hotkey: 'u',
    phase: 3,
    description: 'Quando algo acontece no CRM: conferir condições e executar ações.',
  },
  {
    // Leads: busca por IA + follow-up/remarketing (o que antes ficava nas planilhas do n8n).
    name: 'leads',
    path: '/leads',
    label: 'Leads',
    icon: Sparkles,
    hotkey: 'l',
    phase: 4,
    description: 'Buscar leads com IA e acompanhar o follow-up pelo WhatsApp.',
    children: [
      {
        name: 'leads-search',
        path: '/leads',
        exact: true,
        label: 'Buscar leads',
        icon: Search,
        phase: 4,
        description: 'Peça em linguagem natural e receba uma lista de leads qualificados.',
      },
      {
        name: 'leads-followup',
        path: '/leads/follow-up',
        label: 'Follow-up',
        icon: MessageCircle,
        phase: 4,
        description: 'Cadências de follow-up e remarketing pelo WhatsApp, enviadas pelo n8n.',
      },
    ],
  },
  {
    name: 'sales',
    path: '/vendas',
    label: 'Vendas',
    icon: ShoppingBag,
    hotkey: 'v',
    phase: 5,
    description: 'Pedidos da Kiwify e da Shopify viram contatos e oportunidades ganhas.',
  },
  {
    name: 'assistant',
    path: '/assistente',
    label: 'Assistente IA',
    icon: Bot,
    hotkey: 'i',
    phase: 4,
    description:
      'Converse com a IA: consulta e monta contatos, tarefas, oportunidades e campanhas.',
  },
  {
    name: 'reports',
    path: '/relatorios',
    label: 'Relatórios',
    icon: ChartColumn,
    hotkey: 'r',
    phase: 3,
    description: 'Conversão, pipeline, MRR, origem dos leads e desempenho.',
  },
]

export const SETTINGS_ITEM = {
  name: 'settings',
  path: '/configuracoes',
  label: 'Configurações',
  icon: Settings,
  hotkey: 's',
  phase: 1,
  description: 'Perfil, API Keys, webhooks, pipelines, campos personalizados e integrações.',
  planned: ['API Keys com escopos', 'Webhooks de saída com HMAC', 'Log de auditoria'],
}

export const DOCS_ITEM = {
  name: 'docs',
  path: '/documentacao',
  label: 'Documentação',
  icon: BookOpen,
  hotkey: 'd',
  phase: 5,
  description: 'Tudo o que o CRM faz e como configurar cada parte.',
}

/** Itens do rodapé do menu lateral. */
export const FOOTER_ITEMS = [DOCS_ITEM, SETTINGS_ITEM]

/** Itens com atalho "G + tecla" (menu principal + rodapé). */
export const ALL_NAV_ITEMS = [...NAV_ITEMS, ...FOOTER_ITEMS]

/**
 * Todas as páginas navegáveis (inclui os submenus), para a paleta Ctrl+K e as rotas.
 * Submenus ganham o rótulo do grupo: "Marketing: Campanhas".
 */
export const NAV_PAGES = ALL_NAV_ITEMS.flatMap((item) =>
  item.children
    ? item.children.map((child) => ({
        ...child,
        group: item,
        label: `${item.label}: ${child.label}`,
        hotkey: child.path === item.path ? item.hotkey : undefined,
      }))
    : [item],
)
