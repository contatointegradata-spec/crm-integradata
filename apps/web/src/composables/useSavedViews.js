import { ref, watch } from 'vue'

/**
 * "Visões" salvas (filtros com nome) guardadas no navegador.
 * São preferências pessoais de quem usa; não vão para o servidor (ADR-019).
 */
export function useSavedViews(storageKey) {
  const key = `crm.views.${storageKey}`
  let initial
  try {
    initial = JSON.parse(localStorage.getItem(key) ?? '[]')
  } catch {
    initial = []
  }
  const views = ref(Array.isArray(initial) ? initial : [])

  watch(
    views,
    (value) => {
      try {
        localStorage.setItem(key, JSON.stringify(value))
      } catch {
        /* sem persistência, tudo bem */
      }
    },
    { deep: true },
  )

  function save(name, filters) {
    views.value = [...views.value.filter((v) => v.name !== name), { name, filters }]
  }

  function remove(name) {
    views.value = views.value.filter((v) => v.name !== name)
  }

  return { views, save, remove }
}
