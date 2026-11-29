import { createRouter, createWebHistory } from 'vue-router'

import AppLayout from '@/components/layout/AppLayout.vue'
import { NAV_ITEMS, SETTINGS_ITEM } from '@/lib/navigation'
import TodayPage from '@/pages/TodayPage.vue'
import { useAuthStore } from '@/stores/auth'

const ComingSoonPage = () => import('@/pages/ComingSoonPage.vue')

// Módulos ainda em construção apontam para a tela "em andamento". Conforme cada fase
// fica pronta, troque o `component` pela página real.
const moduleRoutes = [...NAV_ITEMS.filter((i) => i.path !== '/'), SETTINGS_ITEM].map((item) => ({
  path: item.path.slice(1),
  name: item.name,
  component: ComingSoonPage,
  meta: { title: item.label, navItem: item },
}))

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
