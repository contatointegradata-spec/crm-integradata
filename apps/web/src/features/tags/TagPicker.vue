<script setup>
/**
 * Seletor de tags com busca e criação rápida ("Criar tag “x”").
 * v-model = lista de ids selecionados.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Check, Plus, Tag } from 'lucide-vue-next'
import { computed, nextTick, ref, watch } from 'vue'

import PopoverPanel from '@/components/ui/PopoverPanel.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useToast } from '@/composables/useToast'
import { normalize } from '@/lib/commands'
import { tagsApi } from '@/lib/crm'

const model = defineModel({ type: Array, default: () => [] })
defineProps({ label: { type: String, default: 'Tags' } })

const open = ref(false)
const query = ref('')
const input = ref(null)
const toast = useToast()
const qc = useQueryClient()

const { data: tags } = useQuery({ queryKey: ['tags'], queryFn: () => tagsApi.list() })

const filtered = computed(() => {
  const q = normalize(query.value)
  return (tags.value ?? []).filter((t) => normalize(t.name).includes(q))
})
const exact = computed(() =>
  (tags.value ?? []).some((t) => normalize(t.name) === normalize(query.value)),
)

watch(open, async (v) => {
  if (v) {
    query.value = ''
    await nextTick()
    input.value?.focus()
  }
})

function toggle(id) {
  model.value = model.value.includes(id)
    ? model.value.filter((x) => x !== id)
    : [...model.value, id]
}

const create = useMutation({
  mutationFn: (name) => tagsApi.create({ name }),
  onSuccess: (tag) => {
    qc.invalidateQueries({ queryKey: ['tags'] })
    model.value = [...model.value, tag.id]
    query.value = ''
  },
  onError: (err) => toast.error(err.message),
})

function onEnter() {
  if (filtered.value.length === 1) toggle(filtered.value[0].id)
  else if (query.value.trim() && !exact.value) create.mutate(query.value.trim())
}
</script>

<template>
  <PopoverPanel v-model:open="open" width="w-64">
    <template #trigger="{ toggle: toggleOpen }">
      <button
        type="button"
        data-popover-trigger
        class="inline-flex h-7 items-center gap-1.5 rounded-full border border-dashed border-border-strong px-2.5 text-xs text-muted transition-colors duration-fast hover:border-brand hover:text-brand"
        :aria-expanded="open"
        @click="toggleOpen"
      >
        <Tag class="size-3.5" aria-hidden="true" /> {{ label }}
      </button>
    </template>
    <input
      ref="input"
      v-model="query"
      type="text"
      placeholder="Buscar ou criar tag…"
      aria-label="Buscar ou criar tag"
      class="mb-1 h-8 w-full rounded-md border border-border px-2.5 text-[13px] font-light focus:border-brand focus:outline-none"
      @keydown.enter.prevent="onEnter"
    />
    <ul class="max-h-56 overflow-y-auto" role="listbox" aria-multiselectable="true">
      <li v-for="tag in filtered" :key="tag.id">
        <button
          type="button"
          role="option"
          :aria-selected="model.includes(tag.id)"
          class="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[13px] hover:bg-surface-muted"
          @click="toggle(tag.id)"
        >
          <Check
            class="size-3.5 shrink-0"
            :class="model.includes(tag.id) ? 'text-brand' : 'invisible'"
            aria-hidden="true"
          />
          <StatusBadge :tone="tag.color">{{ tag.name }}</StatusBadge>
        </button>
      </li>
    </ul>
    <button
      v-if="query.trim() && !exact"
      type="button"
      class="mt-1 flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[13px] text-brand hover:bg-brand-soft"
      :disabled="create.isPending.value"
      @click="create.mutate(query.trim())"
    >
      <Plus class="size-3.5" aria-hidden="true" /> Criar tag “{{ query.trim() }}”
    </button>
    <p v-if="!filtered.length && !query" class="px-2 py-3 text-center text-xs text-muted">
      Nenhuma tag ainda. Digite para criar.
    </p>
  </PopoverPanel>
</template>
