<script setup>
/**
 * Campo de valor em reais. Mostra "1.234,56" e entrega para o v-model a string decimal
 * que a API espera ("1234.56"), ou null se vazio.
 */
import { ref, useId, watch } from 'vue'

import { parseBRL } from '@/lib/format'

defineOptions({ inheritAttrs: false })

const model = defineModel({ type: [String, null], default: null })
defineProps({
  label: { type: String, default: '' },
  error: { type: String, default: '' },
  suffix: { type: String, default: '' },
})

const id = useId()
const text = ref('')
const invalid = ref(false)

const display = (v) =>
  v == null || v === ''
    ? ''
    : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

watch(
  model,
  (v) => {
    if (parseBRL(text.value) !== (v ?? null)) text.value = display(v)
  },
  { immediate: true },
)

function onInput() {
  const parsed = parseBRL(text.value)
  invalid.value = parsed === undefined
  if (!invalid.value) model.value = parsed
}

function onBlur() {
  if (!invalid.value) text.value = display(model.value)
}
</script>

<template>
  <div class="space-y-1.5" :class="$attrs.class">
    <label v-if="label" :for="id" class="block text-[13px] font-normal text-muted">{{
      label
    }}</label>
    <div class="relative">
      <span
        class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-subtle"
      >
        R$
      </span>
      <input
        :id="id"
        v-model="text"
        type="text"
        inputmode="decimal"
        autocomplete="off"
        :aria-invalid="error || invalid ? 'true' : undefined"
        class="block h-10 w-full rounded-md border border-border bg-bg pl-9 text-sm font-light tabular-nums text-fg placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10 aria-[invalid=true]:border-danger"
        :class="suffix ? 'pr-14' : 'pr-3'"
        placeholder="0,00"
        v-bind="{ ...$attrs, class: undefined }"
        @input="onInput"
        @blur="onBlur"
      />
      <span
        v-if="suffix"
        class="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-subtle"
      >
        {{ suffix }}
      </span>
    </div>
    <p v-if="error || invalid" class="text-xs text-danger-fg">
      {{ error || 'Valor inválido. Ex.: 1.500,00' }}
    </p>
  </div>
</template>
