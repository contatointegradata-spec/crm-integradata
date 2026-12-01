<script setup>
/** Mostra um valor sensível (token, chave) em fonte monoespaçada com botão de copiar. */
import { Copy } from 'lucide-vue-next'

import { useCopy } from '@/composables/useCopy'

defineProps({
  label: { type: String, required: true },
  value: { type: String, required: true },
  hint: { type: String, default: '' },
})

const copy = useCopy()
</script>

<template>
  <div>
    <span class="mb-1.5 block text-[13px] text-muted">{{ label }}</span>
    <div class="flex items-stretch gap-2">
      <code
        class="min-w-0 flex-1 select-all whitespace-pre-wrap break-all rounded-md border border-border bg-surface px-3 py-2 font-mono text-[13px] text-fg"
        >{{ value }}</code
      >
      <button
        type="button"
        class="shrink-0 rounded-md border border-border px-2.5 text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-fg"
        :aria-label="`Copiar ${label}`"
        @click="copy(value, `${label} copiado`)"
      >
        <Copy class="size-4" aria-hidden="true" />
      </button>
    </div>
    <p v-if="hint" class="mt-1.5 text-xs text-muted">{{ hint }}</p>
  </div>
</template>
