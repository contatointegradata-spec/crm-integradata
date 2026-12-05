/**
 * Seções da Documentação. O texto fica em `content/*.md` (fácil de editar sem mexer no Vue).
 * O `id` também é a âncora usada nos links entre seções, ex.: `[Google](#google-agenda)`.
 */
import {
  Bot,
  CalendarDays,
  ChartColumn,
  FileSignature,
  Inbox,
  LifeBuoy,
  ListChecks,
  Megaphone,
  Target,
  MessageCircle,
  Rocket,
  Server,
  Settings,
  ShoppingBag,
  Sparkles,
  SquareKanban,
  Users,
  Workflow,
  Radar,
} from 'lucide-vue-next'

const files = import.meta.glob('./content/*.md', { query: '?raw', import: 'default', eager: true })
const md = (name) => files[`./content/${name}.md`] ?? ''

export const DOC_SECTIONS = [
  { id: 'inicio', title: 'Começando', icon: Rocket, source: md('01-inicio') },
  { id: 'contatos', title: 'Contatos e empresas', icon: Users, source: md('02-contatos') },
  { id: 'pipeline', title: 'Pipeline', icon: SquareKanban, source: md('03-pipeline') },
  { id: 'contratos', title: 'Contratos', icon: FileSignature, source: md('04-contratos') },
  { id: 'tarefas', title: 'Tarefas e Hoje', icon: ListChecks, source: md('05-tarefas') },
  { id: 'captura', title: 'Captura e formulários', icon: Inbox, source: md('06-captura') },
  { id: 'automacoes', title: 'Automações', icon: Workflow, source: md('07-automacoes') },
  { id: 'leads', title: 'Importar empresas e funil', icon: Sparkles, source: md('08-leads') },
  { id: 'prospeccao', title: 'Prospecção por nicho', icon: Radar, source: md('20-prospeccao') },
  { id: 'whatsapp-e-n8n', title: 'WhatsApp e n8n', icon: MessageCircle, source: md('09-whatsapp') },
  { id: 'google-agenda', title: 'Google Agenda', icon: CalendarDays, source: md('10-google') },
  {
    id: 'meta-facebook-e-instagram',
    title: 'Meta: anúncios e posts',
    icon: Megaphone,
    source: md('11-meta'),
  },
  { id: 'estudio', title: 'Estúdio de conteúdo', icon: Sparkles, source: md('21-estudio') },
  {
    id: 'como-criar-campanhas',
    title: 'Como criar campanhas',
    icon: Target,
    source: md('17-campanhas'),
  },
  { id: 'relatorios', title: 'Relatórios', icon: ChartColumn, source: md('12-relatorios') },
  {
    id: 'configuracoes',
    title: 'Configurações e API',
    icon: Settings,
    source: md('13-configuracoes'),
  },
  { id: 'vendas', title: 'Vendas (Kiwify e Shopify)', icon: ShoppingBag, source: md('19-vendas') },
  { id: 'assistente-ia', title: 'Assistente IA', icon: Bot, source: md('18-assistente') },
  { id: 'claude-mcp', title: 'Claude (MCP)', icon: Bot, source: md('14-mcp') },
  {
    id: 'administracao',
    title: 'Servidor, backup e segurança',
    icon: Server,
    source: md('15-administracao'),
  },
  { id: 'problemas', title: 'Problemas comuns', icon: LifeBuoy, source: md('16-problemas') },
]

/** Texto sem acento e minúsculo, para a busca. */
export const normalize = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
