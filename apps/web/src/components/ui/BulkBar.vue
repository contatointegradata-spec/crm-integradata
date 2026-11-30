<script setup>
/** Barra de ações em massa (aparece quando há linhas selecionadas). */
import { X } from 'lucide-vue-next'

defineProps({ count: { type: Number, required: true } })
const emit = defineEmits(['clear'])
</script>

<template>
  <Transition name="pop">
    <div
      v-if="count"
      role="region"
      aria-label="Ações em massa"
      class="fixed bottom-5 left-1/2 z-30 flex -translate-x-1/2 flex-wrap items-center gap-2 rounded-xl border border-border bg-bg px-3 py-2 shadow-popover"
    >
      <span class="px-1 text-[13px] text-muted">
        {{ count }} {{ count === 1 ? 'selecionado' : 'selecionados' }}
      </span>
      <slot />
      <button
        type="button"
        class="rounded-md p-1.5 text-muted hover:bg-surface-muted hover:text-fg"
        aria-label="Limpar seleção"
        @click="emit('clear')"
      >
        <X class="size-4" aria-hidden="true" />
      </button>
    </div>
  </Transition>
</template>
