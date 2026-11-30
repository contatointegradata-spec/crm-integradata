<script setup>
/**
 * Combobox para escolher uma empresa (ou contato) buscando na API.
 * v-model = { id, name } | null. Com `allowCreate`, oferece "Criar “nome”" e devolve
 * { id: null, name } — a API cria a empresa pelo nome (company_name).
 */
import { refDebounced } from '@vueuse/core'
import { useQuery } from '@tanstack/vue-query'
import { Building2, Plus, User, X } from 'lucide-vue-next'
import { computed, ref, useId } from 'vue'

import { companiesApi, contactsApi } from '@/lib/crm'

const model = defineModel({ type: [Object, null], default: null })
const props = defineProps({
  label: { type: String, default: '' },
  /** company | contact */
  kind: { type: String, default: 'company' },
  allowCreate: { type: Boolean, default: false },
  placeholder: { type: String, default: 'Buscar…' },
})

const id = useId()
const query = ref('')
const open = ref(false)
const active = ref(0)
const debounced = refDebounced(query, 200)

const apiFor = computed(() => (props.kind === 'company' ? companiesApi : contactsApi))
const { data } = useQuery({
  queryKey: computed(() => [`${props.kind}-picker`, debounced.value]),
  queryFn: () => apiFor.value.list({ q: debounced.value, limit: 8, sort: 'name' }),
  enabled: open,
})

const options = computed(() => {
  const items = (data.value?.items ?? []).map((i) => ({ id: i.id, name: i.name }))
  const q = query.value.trim()
  if (props.allowCreate && q && !items.some((i) => i.name.toLowerCase() === q.toLowerCase())) {
    items.push({ id: null, name: q, create: true })
  }
  return items
})

// Fecha depois do clique na opção (mousedown já escolheu).
function closeSoon() {
  setTimeout(() => (open.value = false), 150)
}

function choose(option) {
  if (!option) return
  model.value = { id: option.id, name: option.name }
  query.value = ''
  open.value = false
}

function onKeydown(event) {
  const n = options.value.length
  if (event.key === 'ArrowDown' && n) {
    event.preventDefault()
    open.value = true
    active.value = (active.value + 1) % n
  } else if (event.key === 'ArrowUp' && n) {
    event.preventDefault()
    active.value = (active.value - 1 + n) % n
  } else if (event.key === 'Enter' && open.value) {
    event.preventDefault()
    choose(options.value[active.value])
  } else if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    event.stopPropagation()
    open.value = false
  }
}

const Icon = computed(() => (props.kind === 'company' ? Building2 : User))
</script>

<template>
  <div class="space-y-1.5">
    <label v-if="label" :for="id" class="block text-[13px] font-normal text-muted">{{
      label
    }}</label>
    <div
      v-if="model"
      class="flex h-10 items-center gap-2 rounded-md border border-border bg-surface px-3 text-sm"
    >
      <component :is="Icon" class="size-4 text-muted" aria-hidden="true" />
      <span class="flex-1 truncate">{{ model.name }}</span>
      <span v-if="!model.id" class="text-xs text-muted">(nova)</span>
      <button
        type="button"
        class="rounded p-1 text-muted hover:bg-surface-muted hover:text-fg"
        :aria-label="`Remover ${model.name}`"
        @click="model = null"
      >
        <X class="size-3.5" aria-hidden="true" />
      </button>
    </div>
    <div v-else class="relative">
      <input
        :id="id"
        v-model="query"
        type="text"
        role="combobox"
        autocomplete="off"
        :aria-expanded="open"
        :aria-controls="`${id}-list`"
        :aria-activedescendant="open && options.length ? `${id}-opt-${active}` : undefined"
        :placeholder="placeholder"
        class="block h-10 w-full rounded-md border border-border bg-bg px-3 text-sm font-light text-fg placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
        @focus="open = true"
        @input="((open = true), (active = 0))"
        @blur="closeSoon"
        @keydown="onKeydown"
      />
      <ul
        v-if="open && options.length"
        :id="`${id}-list`"
        role="listbox"
        class="absolute z-50 mt-1 max-h-60 w-full overflow-y-auto rounded-lg border border-border bg-bg p-1 shadow-popover"
      >
        <li
          v-for="(opt, i) in options"
          :id="`${id}-opt-${i}`"
          :key="opt.id ?? 'new'"
          role="option"
          :aria-selected="i === active"
          class="flex cursor-pointer items-center gap-2 rounded-md px-2.5 py-1.5 text-sm"
          :class="i === active ? 'bg-surface-muted' : ''"
          @mousedown.prevent="choose(opt)"
          @mousemove="active = i"
        >
          <Plus v-if="opt.create" class="size-4 text-brand" aria-hidden="true" />
          <component :is="Icon" v-else class="size-4 text-muted" aria-hidden="true" />
          <span :class="opt.create ? 'text-brand' : ''">
            {{ opt.create ? `Criar “${opt.name}”` : opt.name }}
          </span>
        </li>
      </ul>
    </div>
  </div>
</template>
