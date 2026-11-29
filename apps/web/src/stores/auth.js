import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { ApiError, api, setCsrfToken } from '@/lib/api'

export const useAuthStore = defineStore('auth', () => {
  const user = ref(null)
  /** 'idle' (ainda não verificou) | 'loading' | 'ready' */
  const status = ref('idle')

  const isAuthenticated = computed(() => user.value !== null)
  const firstName = computed(() => user.value?.name?.split(' ')[0] ?? '')

  function setSession(data) {
    user.value = data.user
    setCsrfToken(data.csrf_token)
  }

  function clear() {
    user.value = null
    setCsrfToken(null)
  }

  /** Descobre se já existe sessão (cookie). Nunca lança erro: sem sessão = deslogado. */
  async function fetchMe() {
    status.value = 'loading'
    try {
      setSession(await api('/auth/me'))
    } catch (err) {
      if (!(err instanceof ApiError)) throw err
      clear()
    } finally {
      status.value = 'ready'
    }
  }

  async function login(email, password) {
    setSession(await api('/auth/login', { method: 'POST', body: { email, password } }))
  }

  async function logout() {
    try {
      await api('/auth/logout', { method: 'POST' })
    } finally {
      clear()
    }
  }

  return { user, status, isAuthenticated, firstName, fetchMe, login, logout, clear }
})
