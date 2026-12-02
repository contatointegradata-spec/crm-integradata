<script setup>
/**
 * Follow-up e remarketing pelo WhatsApp.
 * O CRM decide QUANDO (cadências, horário comercial, limite diário, para quando o lead responde);
 * o n8n (fluxo 07) recebe o evento `followup.due`, escreve a mensagem com IA e envia.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { MessageCircle, Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import CadenceDialog from '@/features/followups/CadenceDialog.vue'
import { delayLabel, RUN_STATUS, TRIGGERS } from '@/features/followups/constants'
import { followupsApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'

const TABS = [
  { key: 'pending', label: 'Fila' },
  { key: 'history', label: 'Histórico' },
  { key: 'cadences', label: 'Cadências' },
]
const tab = ref('pending')

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()

const stats = useQuery({ queryKey: ['followups', 'stats'], queryFn: followupsApi.stats })
const cadences = useQuery({ queryKey: ['followups', 'cadences'], queryFn: followupsApi.cadences })
const runs = useQuery({
  queryKey: computed(() => ['followups', 'runs', tab.value]),
  queryFn: () =>
    followupsApi.runs(tab.value === 'pending' ? { status: 'pending' } : { limit: 200 }),
  enabled: computed(() => tab.value !== 'cadences'),
})
const history = computed(() =>
  (runs.data.value ?? []).filter((r) => r.status === 'done' || r.status === 'stopped'),
)

const opened = ref(null) // run com as mensagens abertas
const messages = useQuery({
  queryKey: computed(() => ['followups', opened.value, 'messages']),
  queryFn: () => followupsApi.messages(opened.value),
  enabled: computed(() => !!opened.value),
})

const dialog = ref({ open: false, cadence: null })
const invalidate = () => qc.invalidateQueries({ queryKey: ['followups'] })

const stop = useMutation({
  mutationFn: (id) => followupsApi.stop(id),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})
const removeCadence = useMutation({
  mutationFn: (id) => followupsApi.removeCadence(id),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})

async function askStop(run) {
  const ok = await confirm({
    title: `Cancelar o follow-up de ${run.contact_name}?`,
    message: 'Nenhuma mensagem desta cadência será enviada a ele.',
    confirmLabel: 'Cancelar follow-up',
    danger: true,
  })
  if (ok) stop.mutate(run.id)
}
async function askRemove(c) {
  const ok = await confirm({
    title: `Excluir a cadência “${c.name}”?`,
    message: c.active_runs
      ? `${c.active_runs} contato(s) estão nela e deixarão de receber as mensagens.`
      : 'Ninguém está nela agora.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) removeCadence.mutate(c.id)
}
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 class="page-title">Follow-up</h1>
        <p class="mt-1 max-w-2xl text-sm text-muted">
          O CRM decide quando falar com cada lead; o n8n escreve a mensagem com IA e envia pelo
          WhatsApp. O follow-up para sozinho quando o lead responde, agenda reunião, fecha ou pede
          para não receber.
        </p>
      </div>
      <BaseButton @click="dialog = { open: true, cadence: null }">
        <Plus class="size-4" aria-hidden="true" /> Nova cadência
      </BaseButton>
    </header>

    <dl class="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
      <div class="rounded-lg border border-border p-4">
        <dt class="text-[13px] text-muted">Agendados</dt>
        <dd class="mt-1 text-2xl font-light">{{ stats.data.value?.active ?? '–' }}</dd>
      </div>
      <div class="rounded-lg border border-border p-4">
        <dt class="text-[13px] text-muted">Enviando agora</dt>
        <dd class="mt-1 text-2xl font-light">{{ stats.data.value?.waiting ?? '–' }}</dd>
      </div>
      <div class="rounded-lg border border-border p-4">
        <dt class="text-[13px] text-muted">Enviados hoje</dt>
        <dd class="mt-1 text-2xl font-light">
          {{ stats.data.value?.sent_today ?? '–' }}
          <span class="text-sm text-subtle">/ {{ stats.data.value?.daily_limit ?? '–' }}</span>
        </dd>
      </div>
      <div class="rounded-lg border border-border p-4">
        <dt class="text-[13px] text-muted">Cadências ativas</dt>
        <dd class="mt-1 text-2xl font-light">
          {{ (cadences.data.value ?? []).filter((c) => c.is_active).length }}
        </dd>
      </div>
    </dl>

    <div role="tablist" aria-label="Follow-up" class="mb-4 flex gap-1 border-b border-border">
      <button
        v-for="t in TABS"
        :key="t.key"
        type="button"
        role="tab"
        :aria-selected="tab === t.key"
        class="-mb-px border-b-2 px-3 py-2 text-sm transition-colors duration-fast"
        :class="
          tab === t.key ? 'border-brand text-fg' : 'border-transparent text-muted hover:text-fg'
        "
        @click="tab = t.key"
      >
        {{ t.label }}
      </button>
    </div>

    <!-- Fila -->
    <section v-if="tab === 'pending'" role="tabpanel">
      <p v-if="runs.isPending.value" class="text-sm text-muted">Carregando…</p>
      <EmptyState
        v-else-if="!runs.data.value?.length"
        :icon="MessageCircle"
        title="Nenhum follow-up na fila"
        description="Quando o agente do WhatsApp qualificar um lead, a cadência começa aqui."
      />
      <div v-else class="overflow-x-auto rounded-lg border border-border">
        <table class="w-full text-sm">
          <thead class="bg-surface text-left text-[13px] text-muted">
            <tr>
              <th class="px-4 py-2 font-normal">Contato</th>
              <th class="px-4 py-2 font-normal">Cadência</th>
              <th class="px-4 py-2 font-normal">Passo</th>
              <th class="px-4 py-2 font-normal">Próximo envio</th>
              <th class="px-4 py-2 font-normal">Situação</th>
              <th class="px-4 py-2"><span class="sr-only">Ações</span></th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-for="r in runs.data.value" :key="r.id">
              <td class="px-4 py-2.5">
                <RouterLink :to="`/contatos/${r.contact_id}`" class="hover:underline">
                  {{ r.contact_name }}
                </RouterLink>
              </td>
              <td class="px-4 py-2.5 text-muted">{{ r.cadence_name }}</td>
              <td class="px-4 py-2.5 tabular-nums">{{ r.step }}/{{ r.total_steps }}</td>
              <td class="px-4 py-2.5 tabular-nums">{{ formatDateTime(r.next_at) }}</td>
              <td class="px-4 py-2.5">
                <StatusBadge :tone="RUN_STATUS[r.status]?.tone">
                  {{ RUN_STATUS[r.status]?.label ?? r.status }}
                </StatusBadge>
              </td>
              <td class="px-4 py-2.5 text-right">
                <BaseButton variant="ghost" size="sm" @click="askStop(r)">Cancelar</BaseButton>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- Histórico -->
    <section v-else-if="tab === 'history'" role="tabpanel">
      <p v-if="runs.isPending.value" class="text-sm text-muted">Carregando…</p>
      <EmptyState
        v-else-if="!history.length"
        :icon="MessageCircle"
        title="Sem histórico ainda"
        description="Follow-ups concluídos ou interrompidos aparecem aqui."
      />
      <ul v-else class="divide-y divide-border rounded-lg border border-border">
        <li v-for="r in history" :key="r.id" class="px-4 py-3">
          <button
            type="button"
            class="flex w-full flex-wrap items-center gap-x-3 gap-y-1 text-left text-sm"
            :aria-expanded="opened === r.id"
            @click="opened = opened === r.id ? null : r.id"
          >
            <span class="font-normal">{{ r.contact_name }}</span>
            <span class="text-muted">{{ r.cadence_name }}</span>
            <StatusBadge :tone="RUN_STATUS[r.status]?.tone">
              {{ RUN_STATUS[r.status]?.label }}
            </StatusBadge>
            <span v-if="r.stop_reason" class="text-[13px] text-subtle">{{ r.stop_reason }}</span>
            <span class="ml-auto text-[13px] tabular-nums text-subtle">
              {{ formatDateTime(r.last_sent_at ?? r.created_at) }}
            </span>
          </button>
          <div v-if="opened === r.id" class="mt-3 space-y-2">
            <p v-if="messages.isPending.value" class="text-[13px] text-muted">Carregando…</p>
            <p v-else-if="!messages.data.value?.length" class="text-[13px] text-muted">
              Nenhuma mensagem enviada.
            </p>
            <div
              v-for="m in messages.data.value"
              :key="m.id"
              class="rounded-md bg-surface px-3 py-2 text-[13px]"
            >
              <div class="mb-1 flex gap-2 text-subtle">
                <span>Passo {{ m.step_index + 1 }}</span>
                <span>{{ formatDateTime(m.created_at) }}</span>
                <span v-if="m.status === 'failed'" class="text-danger">falhou: {{ m.error }}</span>
              </div>
              <p class="whitespace-pre-line">{{ m.text }}</p>
            </div>
          </div>
        </li>
      </ul>
    </section>

    <!-- Cadências -->
    <section v-else role="tabpanel" class="space-y-3">
      <p v-if="cadences.isPending.value" class="text-sm text-muted">Carregando…</p>
      <article
        v-for="c in cadences.data.value"
        :key="c.id"
        class="rounded-lg border border-border p-4"
      >
        <header class="flex flex-wrap items-center gap-2">
          <h2 class="text-[15px] font-normal">{{ c.name }}</h2>
          <StatusBadge :tone="c.is_active ? 'success' : 'neutral'">
            {{ c.is_active ? 'Ativa' : 'Pausada' }}
          </StatusBadge>
          <span class="text-[13px] text-muted">
            {{ TRIGGERS[c.trigger] }}
            <template v-if="c.remarketing_days"> ({{ c.remarketing_days }} dias)</template>
          </span>
          <span class="ml-auto text-[13px] text-subtle">{{ c.active_runs }} em andamento</span>
          <BaseButton
            variant="ghost"
            size="icon"
            :aria-label="`Editar ${c.name}`"
            @click="dialog = { open: true, cadence: c }"
          >
            <Pencil class="size-4" aria-hidden="true" />
          </BaseButton>
          <BaseButton
            variant="ghost"
            size="icon"
            :aria-label="`Excluir ${c.name}`"
            @click="askRemove(c)"
          >
            <Trash2 class="size-4" aria-hidden="true" />
          </BaseButton>
        </header>
        <ol class="mt-3 space-y-1.5 text-sm">
          <li v-for="(s, i) in c.steps" :key="i" class="flex gap-3">
            <span class="w-24 shrink-0 tabular-nums text-subtle">
              {{ i === 0 ? '' : '+' }}{{ delayLabel(s.delay_hours) }}
            </span>
            <span class="text-muted">{{ s.objective }}</span>
          </li>
        </ol>
        <p v-if="c.business_hours" class="mt-2 text-[12px] text-subtle">
          Horário comercial: {{ c.start_hour }}h às {{ c.end_hour }}h
        </p>
      </article>
    </section>

    <CadenceDialog
      :open="dialog.open"
      :cadence="dialog.cadence"
      @close="dialog = { open: false, cadence: null }"
    />
  </div>
</template>
