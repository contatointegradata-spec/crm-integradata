<script setup>
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Trash2 } from 'lucide-vue-next'
import { ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { tagsApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const COLORS = [
  ['neutral', 'Cinza'],
  ['brand', 'Grafite'],
  ['info', 'Azul'],
  ['success', 'Verde'],
  ['warning', 'Laranja'],
  ['danger', 'Vermelho'],
]

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const { data: tags, isPending } = useQuery({ queryKey: ['tags'], queryFn: () => tagsApi.list() })

const newName = ref('')
const newColor = ref('brand')
const invalidate = () => {
  qc.invalidateQueries({ queryKey: ['tags'] })
  qc.invalidateQueries({ queryKey: ['contacts'] })
  qc.invalidateQueries({ queryKey: ['companies'] })
}

const create = useMutation({
  mutationFn: () => tagsApi.create({ name: newName.value, color: newColor.value }),
  onSuccess: () => {
    newName.value = ''
    invalidate()
  },
  onError: (err) => toast.error(errorMessage(err)),
})
const update = useMutation({
  mutationFn: ({ id, ...body }) => tagsApi.update(id, body),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})
const remove = useMutation({
  mutationFn: (id) => tagsApi.remove(id),
  onSuccess: invalidate,
})

async function askRemove(tag) {
  const usage = tag.contacts_count + tag.companies_count
  const ok = await confirm({
    title: `Excluir a tag “${tag.name}”?`,
    message: usage
      ? `Ela será removida de ${usage} registro(s). Esta ação não pode ser desfeita.`
      : 'Ela não está em uso.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(tag.id)
}

function rename(tag, event) {
  const name = event.target.value.trim()
  if (name && name !== tag.name) update.mutate({ id: tag.id, name })
  else event.target.value = tag.name
}
</script>

<template>
  <div>
    <form
      class="mb-5 flex flex-wrap items-end gap-2"
      @submit.prevent="newName.trim() && create.mutate()"
    >
      <label class="flex-1">
        <span class="mb-1.5 block text-[13px] text-muted">Nova tag</span>
        <input
          v-model="newName"
          type="text"
          maxlength="60"
          placeholder="Ex.: vip, indicação, agro"
          class="h-9 w-full rounded-md border border-border px-3 text-sm font-light focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
        />
      </label>
      <label>
        <span class="mb-1.5 block text-[13px] text-muted">Cor</span>
        <select
          v-model="newColor"
          class="h-9 rounded-md border border-border px-2 text-sm font-light focus:border-brand focus:outline-none"
        >
          <option v-for="[value, label] in COLORS" :key="value" :value="value">{{ label }}</option>
        </select>
      </label>
      <BaseButton type="submit" size="md" :loading="create.isPending.value">Criar</BaseButton>
    </form>

    <p v-if="isPending" class="text-sm text-muted">Carregando…</p>
    <ul v-else class="divide-y divide-border rounded-lg border border-border">
      <li v-for="tag in tags" :key="tag.id" class="flex flex-wrap items-center gap-3 px-4 py-2.5">
        <StatusBadge :tone="tag.color" class="shrink-0">●</StatusBadge>
        <input
          :value="tag.name"
          type="text"
          maxlength="60"
          :aria-label="`Nome da tag ${tag.name}`"
          class="h-8 min-w-0 flex-1 rounded-md border border-transparent px-2 text-sm hover:border-border focus:border-brand focus:outline-none"
          @keydown.enter.prevent="$event.target.blur()"
          @blur="rename(tag, $event)"
        />
        <select
          :value="tag.color"
          :aria-label="`Cor da tag ${tag.name}`"
          class="h-8 rounded-md border border-border px-2 text-[13px] font-light"
          @change="update.mutate({ id: tag.id, color: $event.target.value })"
        >
          <option v-for="[value, label] in COLORS" :key="value" :value="value">{{ label }}</option>
        </select>
        <span class="w-36 text-right text-xs text-muted">
          {{ tag.contacts_count }} contato(s) · {{ tag.companies_count }} empresa(s)
        </span>
        <button
          type="button"
          class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-danger"
          :aria-label="`Excluir tag ${tag.name}`"
          @click="askRemove(tag)"
        >
          <Trash2 class="size-4" aria-hidden="true" />
        </button>
      </li>
      <li v-if="!tags?.length" class="px-4 py-8 text-center text-sm text-muted">
        Nenhuma tag criada.
      </li>
    </ul>
  </div>
</template>
