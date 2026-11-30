<script setup>
/**
 * Painel lateral (slide-over): ver/editar um registro sem sair da lista.
 * Mesmo comportamento de acessibilidade do BaseDialog (foco preso, Esc fecha).
 */
import { useEventListener } from '@vueuse/core'
import { X } from 'lucide-vue-next'
import { nextTick, ref, useId, watch } from 'vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: '' },
  width: { type: String, default: 'max-w-2xl' },
})
const emit = defineEmits(['close'])

const panel = ref(null)
const titleId = useId()
let previousFocus = null

watch(
  () => props.open,
  async (open) => {
    if (open) {
      previousFocus = document.activeElement
      await nextTick()
      panel.value?.focus()
    } else if (previousFocus instanceof HTMLElement && document.contains(previousFocus)) {
      previousFocus.focus()
    }
  },
)

// Escutamos na janela (e não só no painel): depois de salvar algo o foco pode cair no
// <body>, e o Esc precisa continuar fechando. Esc dentro de um campo em edição é tratado
// pelo próprio campo (preventDefault) e diálogos por cima param a propagação.
useEventListener(window, 'keydown', (event) => {
  if (props.open && event.key === 'Escape' && !event.defaultPrevented) emit('close')
})
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div v-if="open" class="fixed inset-0 z-40 bg-fg/15" @click="emit('close')" />
    </Transition>
    <Transition name="slide-right">
      <aside
        v-if="open"
        ref="panel"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="titleId"
        tabindex="-1"
        class="fixed inset-y-0 right-0 z-40 flex w-full flex-col border-l border-border bg-bg shadow-popover focus:outline-none"
        :class="width"
      >
        <header class="flex h-14 shrink-0 items-center gap-2 border-b border-border px-5">
          <h2 :id="titleId" class="flex-1 truncate text-[15px] font-normal">{{ title }}</h2>
          <slot name="actions" />
          <button
            type="button"
            class="-mr-1.5 rounded-md p-1.5 text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-fg"
            aria-label="Fechar painel"
            @click="emit('close')"
          >
            <X class="size-4" aria-hidden="true" />
          </button>
        </header>
        <div class="flex-1 overflow-y-auto">
          <slot />
        </div>
      </aside>
    </Transition>
  </Teleport>
</template>
