<script setup>
/**
 * Lista de tarefas com conclusão em um clique (otimista, com desfazer).
 * `filters` vai direto para GET /tasks (status, due, contact_id, company_id...).
 */
import { vAutoAnimate } from '@formkit/auto-animate/vue'
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Building2, Circle, CircleCheck, Pencil, Repeat, Trash2, User } from 'lucide-vue-next'
import { computed, ref } from 'vue'

import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useToast } from '@/composables/useToast'
import TaskFormDialog from '@/features/tasks/TaskFormDialog.vue'
import { tasksApi } from '@/lib/crm'
import { TASK_KIND, errorMessage, formatDue } from '@/lib/format'

const props = defineProps({
  filters: { type: Object, default: () => ({}) },
  /** tarefas já carregadas (ex.: agenda do "Hoje"); se vier, não busca */
  items: { type: Array, default: null },
  hideLinks: { type: Boolean, default: false },
  emptyText: { type: String, default: 'Nenhuma tarefa por aqui.' },
})

const toast = useToast()
const qc = useQueryClient()
const editing = ref(null)

const query = useQuery({
  queryKey: computed(() => ['tasks', 'list', props.filters]),
  queryFn: () => tasksApi.list(props.filters),
  enabled: computed(() => props.items === null),
})
const tasks = computed(() => props.items ?? query.data.value ?? [])
// Concluídas há pouco continuam visíveis (riscadas) até a próxima recarga.
const justDone = ref(new Set())
// Sempre trocar o Set inteiro: o Vue não percebe .add/.delete dentro de um ref.
const markDone = (id) => (justDone.value = new Set([...justDone.value, id]))
const unmarkDone = (id) => (justDone.value = new Set([...justDone.value].filter((x) => x !== id)))

function invalidate() {
  qc.invalidateQueries({ queryKey: ['tasks'] })
  qc.invalidateQueries({ queryKey: ['today'] })
  // Concluir tarefa gera evento na timeline do contato/empresa.
  qc.invalidateQueries({ predicate: (q) => q.queryKey.at(-1) === 'timeline' })
}

const complete = useMutation({
  mutationFn: (task) => tasksApi.complete(task.id),
  onMutate: (task) => markDone(task.id),
  onSuccess: (res, task) => {
    const next = res.next_task ? ` Próxima: ${formatDue(res.next_task.due_date)}.` : ''
    toast.success(`Tarefa concluída.${next}`, {
      action: {
        label: 'Desfazer',
        onClick: async () => {
          await tasksApi.reopen(task.id)
          if (res.next_task) await tasksApi.remove(res.next_task.id)
          unmarkDone(task.id)
          invalidate()
        },
      },
    })
    qc.invalidateQueries({ predicate: (q) => q.queryKey.at(-1) === 'timeline' })
    setTimeout(invalidate, 1200)
  },
  onError: (err, task) => {
    unmarkDone(task.id)
    toast.error(errorMessage(err))
  },
})

const reopen = useMutation({
  mutationFn: (task) => tasksApi.reopen(task.id),
  onSuccess: invalidate,
})

const remove = useMutation({
  mutationFn: (task) => tasksApi.remove(task.id),
  onSuccess: (_, task) => {
    invalidate()
    toast.info('Tarefa excluída', {
      action: { label: 'Desfazer', onClick: () => tasksApi.restore(task.id).then(invalidate) },
    })
  },
})

function toggle(task) {
  if (task.status === 'done' || justDone.value.has(task.id)) {
    unmarkDone(task.id)
    reopen.mutate(task)
  } else {
    complete.mutate(task)
  }
}

const isDone = (task) => task.status === 'done' || justDone.value.has(task.id)
</script>

<template>
  <div>
    <div v-if="items === null && query.isPending.value" class="space-y-2 p-3">
      <SkeletonBlock v-for="i in 3" :key="i" class="h-11" />
    </div>
    <ul v-else v-auto-animate class="divide-y divide-border">
      <li
        v-for="task in tasks"
        :key="task.id"
        class="group flex items-start gap-3 px-4 py-3 transition-colors duration-fast hover:bg-surface"
      >
        <button
          type="button"
          class="mt-px rounded-full text-border-strong transition-colors duration-fast hover:text-success"
          :aria-label="isDone(task) ? `Reabrir: ${task.title}` : `Concluir: ${task.title}`"
          :aria-pressed="isDone(task)"
          @click="toggle(task)"
        >
          <CircleCheck v-if="isDone(task)" class="size-5 text-success" aria-hidden="true" />
          <Circle v-else class="size-5" :stroke-width="1.5" aria-hidden="true" />
        </button>
        <div class="min-w-0 flex-1">
          <p
            class="text-sm"
            :class="isDone(task) ? 'text-muted line-through decoration-border-strong' : 'text-fg'"
          >
            {{ task.title }}
          </p>
          <div class="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
            <span
              v-if="task.due_date"
              :class="task.is_overdue && !isDone(task) ? 'text-danger-fg' : ''"
            >
              {{ formatDue(task.due_date, task.due_time) }}
            </span>
            <span>{{ TASK_KIND[task.kind] }}</span>
            <Repeat
              v-if="task.recurrence !== 'none'"
              class="size-3"
              aria-label="Tarefa recorrente"
            />
            <StatusBadge v-if="task.priority === 'high'" tone="danger">Alta</StatusBadge>
            <template v-if="!hideLinks">
              <RouterLink
                v-if="task.contact"
                :to="`/contatos/${task.contact.id}`"
                class="inline-flex items-center gap-1 hover:text-brand"
              >
                <User class="size-3" aria-hidden="true" />{{ task.contact.name }}
              </RouterLink>
              <RouterLink
                v-if="task.company"
                :to="`/empresas/${task.company.id}`"
                class="inline-flex items-center gap-1 hover:text-brand"
              >
                <Building2 class="size-3" aria-hidden="true" />{{ task.company.name }}
              </RouterLink>
            </template>
          </div>
        </div>
        <div
          class="flex gap-0.5 opacity-0 transition-opacity focus-within:opacity-100 group-hover:opacity-100"
        >
          <button
            type="button"
            class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-fg"
            :aria-label="`Editar: ${task.title}`"
            @click="editing = task"
          >
            <Pencil class="size-3.5" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-danger"
            :aria-label="`Excluir: ${task.title}`"
            @click="remove.mutate(task)"
          >
            <Trash2 class="size-3.5" aria-hidden="true" />
          </button>
        </div>
      </li>
      <li v-if="!tasks.length" class="px-4 py-8 text-center text-sm text-muted">
        <slot name="empty">{{ emptyText }}</slot>
      </li>
    </ul>
    <TaskFormDialog :open="Boolean(editing)" :task="editing" @close="editing = null" />
  </div>
</template>
