<script setup>
/**
 * Campo com edição inline: mostra o valor; clique (ou Enter com foco) para editar.
 * Enter salva, Esc cancela, sair do campo salva. No textarea, Ctrl/⌘+Enter salva.
 * Emite `save(valor)` só se o valor mudou; o pai faz a chamada à API.
 */
import { Pencil } from 'lucide-vue-next'
import { nextTick, ref } from 'vue'

const props = defineProps({
  value: { type: [String, Number, null], default: null },
  label: { type: String, required: true },
  /** text | email | url | date | textarea | select | number */
  type: { type: String, default: 'text' },
  /** para select: [{ value, label }] */
  options: { type: Array, default: () => [] },
  placeholder: { type: String, default: 'Adicionar' },
  /** texto exibido (ex.: telefone formatado); padrão = value */
  display: { type: String, default: null },
  error: { type: String, default: '' },
  readonly: { type: Boolean, default: false },
})
const emit = defineEmits(['save'])

const editing = ref(false)
const draft = ref('')
const input = ref(null)
let cancelled = false

async function start() {
  if (props.readonly) return
  draft.value = props.value ?? ''
  cancelled = false
  editing.value = true
  await nextTick()
  input.value?.focus()
  if (input.value?.select && props.type !== 'select') input.value.select()
}

function commit() {
  if (!editing.value || cancelled) return
  editing.value = false
  const value = typeof draft.value === 'string' ? draft.value.trim() : draft.value
  const normalized = value === '' ? null : value
  if (normalized !== (props.value ?? null)) emit('save', normalized)
}

function cancel(event) {
  event.preventDefault() // não deixa o Esc fechar o painel/diálogo
  cancelled = true
  editing.value = false
}

function onKeydown(event) {
  if (event.key === 'Escape') return cancel(event)
  if (event.key !== 'Enter') return
  if (props.type === 'textarea' && !(event.ctrlKey || event.metaKey)) return
  event.preventDefault()
  commit()
}

const optionLabel = (v) => props.options.find((o) => o.value === v)?.label
</script>

<template>
  <div class="group grid grid-cols-[minmax(0,9rem)_1fr] items-start gap-3 py-1.5">
    <span class="pt-1.5 text-[13px] text-muted">{{ label }}</span>
    <div class="min-w-0">
      <template v-if="editing">
        <select
          v-if="type === 'select'"
          ref="input"
          v-model="draft"
          class="h-8 w-full rounded-md border border-brand bg-bg px-2 text-sm font-light ring-4 ring-brand/10 focus:outline-none"
          :aria-label="label"
          @change="commit"
          @blur="commit"
          @keydown="onKeydown"
        >
          <option value="">—</option>
          <option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
        <textarea
          v-else-if="type === 'textarea'"
          ref="input"
          v-model="draft"
          rows="4"
          class="w-full rounded-md border border-brand bg-bg px-2 py-1.5 text-sm font-light ring-4 ring-brand/10 focus:outline-none"
          :aria-label="label"
          @blur="commit"
          @keydown="onKeydown"
        />
        <input
          v-else
          ref="input"
          v-model="draft"
          :type="type"
          class="h-8 w-full rounded-md border border-brand bg-bg px-2 text-sm font-light ring-4 ring-brand/10 focus:outline-none"
          :aria-label="label"
          @blur="commit"
          @keydown="onKeydown"
        />
      </template>
      <button
        v-else
        type="button"
        class="flex min-h-8 w-full items-center gap-2 rounded-md px-2 py-1 text-left text-sm transition-colors duration-fast"
        :class="readonly ? 'cursor-default' : 'hover:bg-surface-muted'"
        :aria-label="readonly ? label : `Editar ${label}`"
        @click="start"
      >
        <span
          class="min-w-0 flex-1 whitespace-pre-line break-words"
          :class="value == null || value === '' ? 'text-subtle' : 'text-fg'"
        >
          <slot :value="value">
            {{
              value == null || value === ''
                ? readonly
                  ? '—'
                  : placeholder
                : (display ?? optionLabel(value) ?? value)
            }}
          </slot>
        </span>
        <Pencil
          v-if="!readonly"
          class="size-3.5 shrink-0 text-subtle opacity-0 transition-opacity group-hover:opacity-100"
          aria-hidden="true"
        />
      </button>
      <p v-if="error" class="mt-1 px-2 text-xs text-danger-fg">{{ error }}</p>
    </div>
  </div>
</template>
