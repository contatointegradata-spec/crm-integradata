<script setup>
import { Bookmark, Trash2 } from 'lucide-vue-next'
import { ref } from 'vue'

import PopoverPanel from '@/components/ui/PopoverPanel.vue'
import { useSavedViews } from '@/composables/useSavedViews'

const props = defineProps({
  storageKey: { type: String, required: true },
  current: { type: Object, required: true },
  canSave: { type: Boolean, default: false },
})
const emit = defineEmits(['apply'])

const { views, save, remove } = useSavedViews(props.storageKey)
const open = ref(false)
const name = ref('')

function saveCurrent() {
  if (!name.value.trim()) return
  save(name.value.trim(), props.current)
  name.value = ''
}
</script>

<template>
  <PopoverPanel v-model:open="open" align="right" width="w-64">
    <template #trigger="{ toggle }">
      <button
        type="button"
        data-popover-trigger
        class="inline-flex h-9 items-center gap-1.5 rounded-md border border-border px-3 text-[13px] text-muted hover:border-border-strong hover:text-fg"
        :aria-expanded="open"
        @click="toggle"
      >
        <Bookmark class="size-3.5" aria-hidden="true" /> Visões
      </button>
    </template>
    <template #default="{ close }">
      <ul v-if="views.length" class="mb-1">
        <li v-for="v in views" :key="v.name" class="group flex items-center">
          <button
            type="button"
            class="flex-1 truncate rounded-md px-2 py-1.5 text-left text-[13px] hover:bg-surface-muted"
            @click="(emit('apply', v.filters), close())"
          >
            {{ v.name }}
          </button>
          <button
            type="button"
            class="rounded p-1 text-subtle opacity-0 hover:text-danger focus:opacity-100 group-hover:opacity-100"
            :aria-label="`Excluir visão ${v.name}`"
            @click="remove(v.name)"
          >
            <Trash2 class="size-3.5" aria-hidden="true" />
          </button>
        </li>
      </ul>
      <p v-else class="px-2 py-2 text-xs text-muted">Nenhuma visão salva.</p>
      <form
        v-if="canSave"
        class="flex gap-1 border-t border-border pt-1.5"
        @submit.prevent="saveCurrent"
      >
        <input
          v-model="name"
          type="text"
          placeholder="Salvar filtros atuais como…"
          aria-label="Nome da visão"
          class="h-8 min-w-0 flex-1 rounded-md border border-border px-2 text-[13px] font-light focus:border-brand focus:outline-none"
        />
      </form>
      <p v-else class="border-t border-border px-2 pt-2 text-[11px] text-subtle">
        Aplique filtros para salvar uma visão.
      </p>
    </template>
  </PopoverPanel>
</template>
