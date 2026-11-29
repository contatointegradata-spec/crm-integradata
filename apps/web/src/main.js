import '@fontsource-variable/inter'
import './styles/main.css'

import { autoAnimatePlugin } from '@formkit/auto-animate/vue'
import { VueQueryPlugin } from '@tanstack/vue-query'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import { queryClient } from './app/queryClient'
import { router } from './app/router'
import { onUnauthorized } from './lib/api'
import { useAuthStore } from './stores/auth'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(router)
app.use(VueQueryPlugin, { queryClient })
app.use(autoAnimatePlugin)

// Sessão expirou no meio do uso: limpa o estado e volta para o login.
onUnauthorized(() => {
  useAuthStore(pinia).clear()
  queryClient.clear()
  const current = router.currentRoute.value
  if (current.name !== 'login') {
    router.push({ name: 'login', query: { redirect: current.fullPath } })
  }
})

app.mount('#app')
