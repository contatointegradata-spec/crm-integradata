import { defineStore } from 'pinia'
import { ref, watch } from 'vue'

import { setMarketingAccount } from '@/lib/api'

const SIDEBAR_KEY = 'crm.sidebarCollapsed'
const PIPELINE_KEY = 'crm.pipelineId'
const MARKETING_ACCOUNT_KEY = 'crm.marketingAccountId'

// localStorage pode falhar (aba anônima, bloqueio): é só uma preferência, então ignoramos.
function readBool(key) {
  try {
    return localStorage.getItem(key) === '1'
  } catch {
    return false
  }
}

function writeBool(key, value) {
  try {
    localStorage.setItem(key, value ? '1' : '0')
  } catch {
    /* sem persistência, tudo bem */
  }
}

function readString(key) {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function writeString(key, value) {
  try {
    if (value) localStorage.setItem(key, value)
    else localStorage.removeItem(key)
  } catch {
    /* sem persistência, tudo bem */
  }
}

export const useUiStore = defineStore('ui', () => {
  const sidebarCollapsed = ref(readBool(SIDEBAR_KEY))
  const mobileNavOpen = ref(false)
  const paletteOpen = ref(false)
  const paletteQuery = ref('')
  const shortcutsOpen = ref(false)
  // Diálogo global de criação: 'contact' | 'company' | 'task' | null (+ valores iniciais)
  const createType = ref(null)
  const createDefaults = ref({})

  // Pipeline escolhido no seletor do topo (lembrado neste navegador)
  const pipelineId = ref(readString(PIPELINE_KEY))

  watch(sidebarCollapsed, (v) => writeBool(SIDEBAR_KEY, v))
  watch(pipelineId, (v) => writeString(PIPELINE_KEY, v))

  // Conta de marketing do seletor do topo (null = Integradata). Vai no header das chamadas.
  const marketingAccountId = ref(readString(MARKETING_ACCOUNT_KEY))
  watch(
    marketingAccountId,
    (v) => {
      writeString(MARKETING_ACCOUNT_KEY, v)
      setMarketingAccount(v)
    },
    { immediate: true },
  )

  function toggleSidebar() {
    sidebarCollapsed.value = !sidebarCollapsed.value
  }

  function openPalette(query = '') {
    shortcutsOpen.value = false
    paletteQuery.value = query
    paletteOpen.value = true
  }

  function closePalette() {
    paletteOpen.value = false
  }

  function openCreate(type, defaults = {}) {
    paletteOpen.value = false
    createDefaults.value = defaults
    createType.value = type
  }

  function closeCreate() {
    createType.value = null
  }

  function openShortcuts() {
    paletteOpen.value = false
    shortcutsOpen.value = true
  }

  return {
    sidebarCollapsed,
    mobileNavOpen,
    paletteOpen,
    paletteQuery,
    shortcutsOpen,
    createType,
    createDefaults,
    pipelineId,
    marketingAccountId,
    openCreate,
    closeCreate,
    toggleSidebar,
    openPalette,
    closePalette,
    openShortcuts,
  }
})
