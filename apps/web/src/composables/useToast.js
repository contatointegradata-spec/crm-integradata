import { reactive } from 'vue'

/**
 * Toasts discretos. Uso:
 *   const toast = useToast()
 *   toast.success('Contato salvo')
 *   toast.info('Contato excluído', { action: { label: 'Desfazer', onClick: restore } })
 */

const toasts = reactive([])
let nextId = 1

function dismiss(id) {
  const i = toasts.findIndex((t) => t.id === id)
  if (i !== -1) toasts.splice(i, 1)
}

function push(type, message, { action = null, duration = 4000 } = {}) {
  const id = nextId++
  toasts.push({ id, type, message, action })
  if (duration > 0) setTimeout(() => dismiss(id), duration)
  return id
}

export function useToast() {
  return {
    toasts,
    dismiss,
    success: (msg, opts) => push('success', msg, opts),
    error: (msg, opts) => push('error', msg, { duration: 6000, ...opts }),
    info: (msg, opts) => push('info', msg, opts),
  }
}
