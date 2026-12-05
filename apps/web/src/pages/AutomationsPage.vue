<script setup>
/**
 * Automações simples (sem canvas): quando algo acontece no CRM, conferir condições e executar
 * ações. Rodam no worker logo após o evento. Fluxos complexos continuam no n8n.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Pencil, Plus, Trash2, Workflow } from 'lucide-vue-next'
import { computed, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import AutomationDialog from '@/features/automations/AutomationDialog.vue'
import { describeAction, OPS, RUN_STATUS } from '@/features/automations/constants'
import { automationsApi, pipelinesApi, prospectingApi, usersApi } from '@/lib/crm'
import { errorMessage, formatDateTime, timeAgo } from '@/lib/format'

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()

const automations = useQuery({ queryKey: ['automations'], queryFn: () => automationsApi.list() })
const triggers = useQuery({
  queryKey: ['automations', 'triggers'],
  queryFn: automationsApi.triggers,
})
const runs = useQuery({
  queryKey: ['automations', 'runs'],
  queryFn: () => automationsApi.runs({ limit: 30 }),
  refetchInterval: 20_000,
})
const pipelines = useQuery({ queryKey: ['pipelines'], queryFn: () => pipelinesApi.list() })
const users = useQuery({ queryKey: ['users'], queryFn: usersApi })

const stages = computed(() =>
  (pipelines.data.value ?? []).flatMap((p) =>
    p.stages.map((s) => ({ ...s, pipelineName: p.name })),
  ),
)
const niches = useQuery({ queryKey: ['prospecting', 'niches'], queryFn: prospectingApi.niches })
const ctx = computed(() => ({
  stages: stages.value,
  users: users.data.value ?? [],
  niches: niches.data.value ?? [],
}))
const triggerLabel = (key) => triggers.data.value?.find((t) => t.key === key)?.label ?? key
const fieldLabel = (trigger, path) =>
  triggers.data.value?.find((t) => t.key === trigger)?.fields.find((f) => f.path === path)?.label ??
  path
const nameOf = (id) => automations.data.value?.find((a) => a.id === id)?.name ?? '—'

const editing = ref(null)
const dialogOpen = ref(false)
function openDialog(a = null) {
  editing.value = a
  dialogOpen.value = true
}
function onSaved() {
  dialogOpen.value = false
  qc.invalidateQueries({ queryKey: ['automations'] })
  toast.success('Automação salva')
}

const toggle = useMutation({
  mutationFn: (a) => automationsApi.update(a.id, { is_active: !a.is_active }),
  onSuccess: () => qc.invalidateQueries({ queryKey: ['automations'] }),
  onError: (err) => toast.error(errorMessage(err)),
})
const remove = useMutation({
  mutationFn: (id) => automationsApi.remove(id),
  onSuccess: () => qc.invalidateQueries({ queryKey: ['automations'] }),
  onError: (err) => toast.error(errorMessage(err)),
})
async function askRemove(a) {
  const ok = await confirm({
    title: `Excluir a automação “${a.name}”?`,
    message: 'O histórico de execuções dela também é apagado.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(a.id)
}
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Automações</h1>
        <p class="mt-1 max-w-2xl text-sm text-muted">
          Regras do tipo “quando acontecer X, se Y, faça Z”. Para fluxos com várias etapas e
          integrações externas, use o n8n (ação “Chamar webhook”).
        </p>
      </div>
      <BaseButton :disabled="!triggers.data.value" @click="openDialog()">
        <Plus class="size-4" aria-hidden="true" />
        Nova automação
      </BaseButton>
    </header>

    <div v-if="automations.isPending.value" class="space-y-3">
      <SkeletonBlock v-for="i in 2" :key="i" class="h-24" />
    </div>
    <div v-else-if="!automations.data.value?.length" class="card">
      <EmptyState
        :icon="Workflow"
        title="Nenhuma automação"
        description="Ex.: quando a oportunidade for para “Reunião agendada”, criar a tarefa “Preparar proposta”."
      >
        <BaseButton @click="openDialog()">Criar primeira automação</BaseButton>
      </EmptyState>
    </div>
    <ul v-else class="space-y-3">
      <li v-for="a in automations.data.value" :key="a.id" class="card p-4">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div class="min-w-0">
            <p class="flex items-center gap-2 text-[15px]">
              {{ a.name }}
              <StatusBadge :tone="a.is_active ? 'success' : 'neutral'">
                {{ a.is_active ? 'Ativa' : 'Pausada' }}
              </StatusBadge>
            </p>
            <p class="mt-1 text-sm text-muted">
              <span class="text-fg">Quando</span> {{ triggerLabel(a.trigger) }}
            </p>
            <p v-for="(c, i) in a.conditions" :key="i" class="text-sm text-muted">
              <span class="text-fg">{{ i === 0 ? 'Se' : 'e' }}</span>
              {{ fieldLabel(a.trigger, c.field) }} {{ OPS[c.op] }}
              <template v-if="c.value">“{{ c.value }}”</template>
            </p>
            <p v-for="(action, i) in a.actions" :key="`a${i}`" class="text-sm text-muted">
              <span class="text-fg">{{ i === 0 ? 'Então' : 'e' }}</span>
              {{ describeAction(action, ctx) }}
            </p>
          </div>
          <div class="flex items-center gap-1">
            <BaseButton size="sm" variant="ghost" @click="toggle.mutate(a)">
              {{ a.is_active ? 'Pausar' : 'Ativar' }}
            </BaseButton>
            <button
              type="button"
              class="rounded-md p-2 text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-fg"
              :aria-label="`Editar ${a.name}`"
              @click="openDialog(a)"
            >
              <Pencil class="size-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="rounded-md p-2 text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-danger-fg"
              :aria-label="`Excluir ${a.name}`"
              @click="askRemove(a)"
            >
              <Trash2 class="size-4" aria-hidden="true" />
            </button>
          </div>
        </div>
        <p class="mt-2 text-xs text-muted">
          {{ a.runs_count }} execução(ões)
          <template v-if="a.last_run_at">
            · última {{ timeAgo(a.last_run_at) }} ({{
              RUN_STATUS[a.last_status]?.label ?? a.last_status
            }})
          </template>
        </p>
      </li>
    </ul>

    <section v-if="runs.data.value?.length" aria-labelledby="runs-title" class="mt-10">
      <h2 id="runs-title" class="mb-3 text-[15px] font-normal">Últimas execuções</h2>
      <ul class="divide-y divide-border rounded-lg border border-border text-sm">
        <li
          v-for="r in runs.data.value"
          :key="r.id"
          class="flex flex-wrap items-center gap-3 px-4 py-2.5"
        >
          <StatusBadge :tone="RUN_STATUS[r.status]?.tone">{{
            RUN_STATUS[r.status]?.label ?? r.status
          }}</StatusBadge>
          <span class="min-w-0 flex-1 truncate">
            {{ nameOf(r.automation_id) }}
            <span class="text-muted">· {{ r.detail || triggerLabel(r.event) }}</span>
          </span>
          <time class="text-xs text-muted" :datetime="r.created_at">{{
            formatDateTime(r.created_at)
          }}</time>
        </li>
      </ul>
    </section>

    <AutomationDialog
      :open="dialogOpen"
      :automation="editing"
      :triggers="triggers.data.value ?? []"
      :stages="stages"
      :users="users.data.value ?? []"
      @close="dialogOpen = false"
      @saved="onSaved"
    />
  </div>
</template>
