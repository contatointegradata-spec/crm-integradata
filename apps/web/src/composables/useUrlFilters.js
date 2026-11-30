import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

/**
 * Filtros guardados na URL (?q=ana&status=lead): dá para recarregar, voltar e
 * compartilhar o link mantendo a mesma lista.
 *   const { filters, setFilter, reset } = useUrlFilters({ q: '', status: [] })
 */
export function useUrlFilters(defaults) {
  const route = useRoute()
  const router = useRouter()

  const filters = computed(() => {
    const result = {}
    for (const [key, def] of Object.entries(defaults)) {
      const raw = route.query[key]
      if (Array.isArray(def)) result[key] = raw == null ? [] : [].concat(raw)
      else result[key] = raw ?? def
    }
    return result
  })

  function setFilters(patch) {
    const query = { ...route.query }
    for (const [key, value] of Object.entries(patch)) {
      const empty = value == null || value === '' || (Array.isArray(value) && !value.length)
      if (empty || value === defaults[key]) delete query[key]
      else query[key] = value
    }
    router.replace({ query })
  }

  const active = computed(() =>
    Object.keys(defaults).some((k) => {
      const v = filters.value[k]
      return Array.isArray(v) ? v.length > 0 : v !== defaults[k] && v !== ''
    }),
  )

  function reset() {
    router.replace({ query: {} })
  }

  return { filters, setFilters, reset, active }
}
