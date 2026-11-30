import { reactive } from 'vue'

/**
 * Confirmação para ações destrutivas, no lugar do window.confirm:
 *   const confirm = useConfirm()
 *   if (await confirm({ title: 'Excluir contato?', confirmLabel: 'Excluir', danger: true })) ...
 * O diálogo (ConfirmHost.vue) fica montado uma vez no App.vue.
 */
const state = reactive({ open: false, options: {}, resolve: null })

export function useConfirm() {
  return (options) =>
    new Promise((resolve) => {
      state.options = { confirmLabel: 'Confirmar', cancelLabel: 'Cancelar', ...options }
      state.resolve = resolve
      state.open = true
    })
}

export function useConfirmState() {
  function answer(value) {
    state.open = false
    state.resolve?.(value)
    state.resolve = null
  }
  return { state, answer }
}
