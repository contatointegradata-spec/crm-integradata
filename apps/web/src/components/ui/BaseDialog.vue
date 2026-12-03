<script setup>
/**
 * Modal acessível: role="dialog", foco preso dentro, Esc fecha e o foco volta
 * para o elemento que abriu.
 */
import { X } from 'lucide-vue-next'
import { nextTick, ref, useId, watch } from 'vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, required: true },
  /** classe de largura máxima, ex.: max-w-lg */
  width: { type: String, default: 'max-w-lg' },
})
const emit = defineEmits(['close'])

const panel = ref(null)
const titleId = useId()
let previousFocus = null

const FOCUSABLE =
  'a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])'

watch(
  () => props.open,
  async (open) => {
    if (open) {
      previousFocus = document.activeElement
      await nextTick()
      panel.value?.querySelector(FOCUSABLE)?.focus()
    } else if (previousFocus instanceof HTMLElement) {
      previousFocus.focus()
    }
  },
)

function onKeydown(event) {
  if (event.key === 'Escape') {
    event.stopPropagation()
    emit('close')
    return
  }
  if (event.key !== 'Tab' || !panel.value) return
  const items = [...panel.value.querySelectorAll(FOCUSABLE)]
  if (!items.length) return
  const first = items[0]
  const last = items[items.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="open"
        class="fixed inset-0 z-50 bg-fg/20 backdrop-blur-[2px]"
        @click="emit('close')"
      />
    </Transition>
    <Transition name="pop">
      <div
        v-if="open"
        class="pointer-events-none fixed inset-0 z-50 flex items-start justify-center p-4 pt-[6vh] sm:pt-[10vh]"
      >
        <div
          ref="panel"
          role="dialog"
          aria-modal="true"
          :aria-labelledby="titleId"
          class="pointer-events-auto flex max-h-[88vh] w-full flex-col rounded-xl border border-border bg-bg shadow-popover sm:max-h-[84vh]"
          :class="width"
          @keydown="onKeydown"
        >
          <header
            class="flex shrink-0 items-center justify-between border-b border-border px-5 py-3.5"
          >
            <h2 :id="titleId" class="text-[15px] font-normal">{{ title }}</h2>
            <button
              type="button"
              class="-mr-1.5 rounded-md p-1.5 text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-fg"
              aria-label="Fechar"
              @click="emit('close')"
            >
              <X class="size-4" aria-hidden="true" />
            </button>
          </header>
          <!-- Conteúdo rola dentro da janela: formulários longos não somem em telas baixas. -->
          <div class="min-h-0 overflow-y-auto px-5 py-4">
            <slot />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
