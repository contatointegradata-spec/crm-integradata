import {
  Building2,
  ChartColumn,
  FileSignature,
  Inbox,
  ListChecks,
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
    name: 'automations',
    path: '/automacoes',
    label: 'Automações',
    icon: Workflow,
    hotkey: 'u',
    phase: 3,
    description: 'Quando algo acontece no CRM: conferir condições e executar ações.',
  },
  {
    name: 'leads',
    path: '/buscar-leads',
    label: 'Buscar leads',
    icon: Sparkles,
    hotkey: 'l',
    phase: 4,
    description: 'Peça em linguagem natural e receba uma lista de leads qualificados.',
    planned: [
      'Interpretação do pedido por IA',
      'Descoberta via Google Places',
      'Filtros (ex.: sem site) e pontuação',
    ],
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

export const ALL_NAV_ITEMS = [...NAV_ITEMS, SETTINGS_ITEM]
