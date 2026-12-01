<script setup>
import { Plus } from 'lucide-vue-next'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import TaskList from '@/features/tasks/TaskList.vue'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const route = useRoute()
const router = useRouter()

// "Todas abertas" é a aba padrão: tarefa nova sempre aparece, seja qual for o prazo.
const TABS = [
  { key: 'open', label: 'Todas abertas', filters: { status: 'open' } },
  { key: 'today', label: 'Hoje e atrasadas', filters: { status: 'open', due: 'today_or_overdue' } },
  { key: 'week', label: 'Próximos 7 dias', filters: { status: 'open', due: 'week' } },
  { key: 'no_date', label: 'Sem prazo', filters: { status: 'open', due: 'no_date' } },
  { key: 'done', label: 'Concluídas', filters: { status: 'done' } },
]
const current = computed(() => TABS.find((t) => t.key === route.query.aba) ?? TABS[0])

const empty = {
  today: 'Nada para hoje. Bom trabalho!',
  week: 'Nenhuma tarefa nos próximos 7 dias.',
  no_date: 'Nenhuma tarefa sem prazo.',
  open: 'Nenhuma tarefa aberta.',
  done: 'Nenhuma tarefa concluída ainda.',
}
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Tarefas</h1>
        <p class="mt-1 text-sm text-muted">Ligações, reuniões, follow-ups e pendências.</p>
      </div>
      <BaseButton size="sm" @click="ui.openCreate('task')">
        <Plus class="size-4" aria-hidden="true" /> Nova tarefa
      </BaseButton>
    </header>

    <div class="mb-4 flex gap-1 overflow-x-auto border-b border-border" role="tablist">
      <button
        v-for="tab in TABS"
        :key="tab.key"
        type="button"
        role="tab"
        :aria-selected="current.key === tab.key"
        class="-mb-px whitespace-nowrap border-b-2 px-3 pb-2.5 text-sm transition-colors duration-fast"
        :class="
          current.key === tab.key
            ? 'border-brand text-fg'
            : 'border-transparent text-muted hover:text-fg'
        "
        @click="router.replace({ query: { aba: tab.key } })"
      >
        {{ tab.label }}
      </button>
    </div>

    <div class="card">
      <TaskList :key="current.key" :filters="current.filters" :empty-text="empty[current.key]" />
    </div>
  </div>
</template>
