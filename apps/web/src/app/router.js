import { createRouter, createWebHistory } from 'vue-router'

import AppLayout from '@/components/layout/AppLayout.vue'
import { FOOTER_ITEMS, NAV_ITEMS } from '@/lib/navigation'
import TodayPage from '@/pages/TodayPage.vue'
import { useAuthStore } from '@/stores/auth'

const ComingSoonPage = () => import('@/pages/ComingSoonPage.vue')

// Páginas prontas. Módulos sem página aqui apontam para a tela "em andamento".
const PAGES = {
  contacts: () => import('@/pages/ContactsPage.vue'),
  companies: () => import('@/pages/CompaniesPage.vue'),
  tasks: () => import('@/pages/TasksPage.vue'),
  pipeline: () => import('@/pages/PipelinePage.vue'),
  contracts: () => import('@/pages/ContractsPage.vue'),
  settings: () => import('@/pages/SettingsPage.vue'),
  docs: () => import('@/pages/DocsPage.vue'),
  capture: () => import('@/pages/CapturePage.vue'),
  automations: () => import('@/pages/AutomationsPage.vue'),
  reports: () => import('@/pages/ReportsPage.vue'),
  assistant: () => import('@/pages/AssistantPage.vue'),
  sales: () => import('@/pages/SalesPage.vue'),
  prospecting: () => import('@/pages/ProspectingPage.vue'),
  'marketing-dashboard': () => import('@/pages/marketing/MarketingDashboardPage.vue'),
  'marketing-campaigns': () => import('@/pages/marketing/CampaignsPage.vue'),
  'marketing-posts': () => import('@/pages/marketing/PostsPage.vue'),
  'marketing-studio': () => import('@/pages/marketing/StudioPage.vue'),
  'marketing-audiences': () => import('@/pages/marketing/AudiencesPage.vue'),
  'marketing-pixel': () => import('@/pages/marketing/PixelPage.vue'),
  'marketing-clients': () => import('@/pages/marketing/ClientsPage.vue'),
}

// Itens com submenu (ex.: Marketing) viram uma rota por filho.
const moduleRoutes = [...NAV_ITEMS.filter((i) => i.path !== '/'), ...FOOTER_ITEMS]
  .flatMap((item) => item.children ?? [item])
  .map((item) => ({
    path: item.path.slice(1),
    name: item.name,
    component: PAGES[item.name] ?? ComingSoonPage,
    meta: { title: item.label, navItem: item },
  }))

const DuplicatesPage = () => import('@/features/dedupe/DuplicatesPage.vue')

// Rotas de detalhe. As fixas ("duplicados") vêm antes de ":id".
const detailRoutes = [
  {
    path: 'contatos/duplicados',
    name: 'contact-duplicates',
    component: DuplicatesPage,
    props: { entity: 'contacts' },
    meta: { title: 'Contatos duplicados' },
  },
  {
    path: 'contatos/:id',
    name: 'contact',
    component: () => import('@/pages/ContactDetailPage.vue'),
    props: true,
    meta: { title: 'Contato' },
  },
  {
    path: 'pipeline/:id',
    name: 'opportunity',
    component: () => import('@/pages/OpportunityDetailPage.vue'),
    props: true,
    meta: { title: 'Oportunidade' },
  },
  {
    path: 'contratos/:id',
    name: 'contract',
    component: () => import('@/pages/ContractDetailPage.vue'),
    props: true,
    meta: { title: 'Contrato' },
  },
  {
    path: 'empresas/duplicadas',
    name: 'company-duplicates',
    component: DuplicatesPage,
    props: { entity: 'companies' },
    meta: { title: 'Empresas duplicadas' },
  },
  {
    path: 'empresas/:id',
    name: 'company',
    component: () => import('@/pages/CompanyDetailPage.vue'),
    props: true,
    meta: { title: 'Empresa' },
  },
]

export const routes = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/pages/LoginPage.vue'),
    meta: { public: true, title: 'Entrar' },
  },
  {
    path: '/',
    component: AppLayout,
    children: [
      { path: '', name: 'today', component: TodayPage, meta: { title: 'Hoje' } },
      ...moduleRoutes,
      ...detailRoutes,
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/pages/NotFoundPage.vue'),
    meta: { public: true, title: 'Não encontrado' },
  },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to) => {
  const auth = useAuthStore()
  if (auth.status === 'idle') await auth.fetchMe()

  if (!to.meta.public && !auth.isAuthenticated) {
    return { name: 'login', query: to.fullPath !== '/' ? { redirect: to.fullPath } : {} }
  }
  if (to.name === 'login' && auth.isAuthenticated) return { path: '/' }
})

router.afterEach((to) => {
  document.title = to.meta.title ? `${to.meta.title} · CRM Integradata` : 'CRM Integradata'
})

// Depois de um deploy, uma aba antiga tenta baixar arquivos (chunks) que não existem mais
// e a navegação falharia em silêncio. Nesse caso recarregamos direto na página pedida.
const CHUNK_ERROR =
  /Failed to fetch dynamically imported module|Importing a module script failed|error loading dynamically imported module/i
router.onError((error, to) => {
  if (CHUNK_ERROR.test(String(error?.message ?? error))) {
    const key = `crm.reload:${to.fullPath}`
    try {
      if (sessionStorage.getItem(key)) return // já tentou uma vez: evita loop
      sessionStorage.setItem(key, '1')
    } catch {
      /* sem sessionStorage: recarrega mesmo assim */
    }
    window.location.assign(to.fullPath)
  }
})
