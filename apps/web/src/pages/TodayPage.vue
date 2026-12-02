<script setup>
import { vAutoAnimate } from '@formkit/auto-animate/vue'
import { useQuery } from '@tanstack/vue-query'
import { CalendarCheck, Circle, CircleCheck, ListPlus, UserPlus, Video } from 'lucide-vue-next'
import { computed } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import TaskList from '@/features/tasks/TaskList.vue'
import { dashboardApi, googleApi, todayApi } from '@/lib/crm'
import { CONTACT_STATUS, formatBRL, timeAgo } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const auth = useAuthStore()
const ui = useUiStore()

const { data: today, isPending } = useQuery({
  queryKey: ['today'],
  queryFn: todayApi,
  refetchInterval: 5 * 60_000, // vira o dia / chegam tarefas novas
})

// Google Agenda (só aparece se a conta estiver conectada em Configurações > Integrações)
const google = useQuery({ queryKey: ['google', 'status'], queryFn: googleApi.status })
const events = useQuery({
  queryKey: ['google', 'today'],
  queryFn: googleApi.today,
  enabled: computed(() => !!google.data.value?.connected),
  refetchInterval: 5 * 60_000,
})
const eventTime = (e) =>
  e.all_day
    ? 'Dia todo'
    : new Date(e.start).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })

const { data: dash, isPending: dashPending } = useQuery({
  queryKey: ['dashboard'],
  queryFn: dashboardApi,
})
const money = computed(() => [
  {
    label: 'MRR',
    value: dash.value ? formatBRL(dash.value.mrr) : '',
    hint: dash.value ? `${dash.value.active_contracts} contrato(s) ativo(s)` : '',
    to: '/contratos',
  },
  {
    label: 'Contratos a renovar (30 dias)',
    value: dash.value?.expiring_30d,
    to: '/contratos?vencendo=1',
    alert: dash.value?.expiring_30d > 0,
  },
  {
    label: 'Parcelas atrasadas',
    value: dash.value?.overdue_installments,
    hint: dash.value?.overdue_installments ? formatBRL(dash.value.overdue_amount) : '',
    to: '/contratos',
    alert: dash.value?.overdue_installments > 0,
  },
  {
    label: 'Pipeline em aberto',
    value: dash.value ? formatBRL(dash.value.pipeline_open_value, { compact: true }) : '',
    hint: dash.value
      ? `ponderado ${formatBRL(dash.value.pipeline_weighted_value, { compact: true })}`
      : '',
    to: '/pipeline?visao=previsao',
  },
])

const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 12) return 'Bom dia'
  if (h < 18) return 'Boa tarde'
  return 'Boa noite'
})

const todayRaw = new Intl.DateTimeFormat('pt-BR', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
}).format(new Date())
const todayLabel = todayRaw.charAt(0).toUpperCase() + todayRaw.slice(1)

const metrics = computed(() => [
  { label: 'Tarefas para hoje', value: today.value?.tasks_today, to: '/tarefas' },
  {
    label: 'Atrasadas',
    value: today.value?.tasks_overdue,
    to: '/tarefas',
    alert: today.value?.tasks_overdue > 0,
  },
  { label: 'Follow-ups pendentes', value: today.value?.follow_ups_pending, to: '/tarefas' },
  { label: 'Contatos novos (7 dias)', value: today.value?.new_leads_7d, to: '/contatos' },
])

const roadmap = [
  { label: 'Fundação: login, layout e paleta de comandos', done: true },
  { label: 'Contatos, empresas, tarefas e timeline', done: true },
  { label: 'Pipeline, contratos em PDF e MRR', done: true },
  { label: 'Captura de leads e integração com n8n', phase: 3 },
  { label: 'MCP e busca de leads com IA', phase: 4 },
]
</script>

<template>
  <div class="page">
    <header class="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <p class="text-sm text-muted">{{ todayLabel }}</p>
        <h1 class="page-title mt-1">{{ greeting }}, {{ auth.firstName }}</h1>
      </div>
      <div class="flex gap-2">
        <BaseButton variant="secondary" size="sm" @click="ui.openCreate('contact')">
          <UserPlus class="size-4" aria-hidden="true" /> Contato
        </BaseButton>
        <BaseButton size="sm" @click="ui.openCreate('task')">
          <ListPlus class="size-4" aria-hidden="true" /> Tarefa
        </BaseButton>
      </div>
    </header>

    <section aria-label="Resumo do dia" class="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
      <RouterLink
        v-for="m in metrics"
        :key="m.label"
        :to="m.to"
        class="card p-4 transition-colors duration-fast hover:border-border-strong sm:p-5"
      >
        <p class="text-[13px] text-muted">{{ m.label }}</p>
        <SkeletonBlock v-if="isPending" class="mt-3 h-8 w-12" />
        <p v-else class="metric mt-3" :class="m.alert ? 'text-danger-fg' : ''">{{ m.value }}</p>
      </RouterLink>
    </section>

    <section
      aria-label="Receita e pipeline"
      class="mt-3 grid grid-cols-2 gap-3 sm:mt-4 sm:gap-4 xl:grid-cols-4"
    >
      <RouterLink
        v-for="m in money"
        :key="m.label"
        :to="m.to"
        class="card p-4 transition-colors duration-fast hover:border-border-strong sm:p-5"
      >
        <p class="text-[13px] text-muted">{{ m.label }}</p>
        <SkeletonBlock v-if="dashPending" class="mt-3 h-8 w-20" />
        <p
          v-else
          class="metric mt-3 !text-[22px] sm:!text-[28px]"
          :class="m.alert ? 'text-warning-fg' : ''"
        >
          {{ m.value }}
        </p>
        <p v-if="m.hint" class="mt-1.5 text-xs text-muted">{{ m.hint }}</p>
      </RouterLink>
    </section>

    <div class="mt-6 grid gap-6 lg:grid-cols-[1fr_380px]">
      <section class="card" aria-labelledby="agenda-title">
        <header class="flex items-center justify-between border-b border-border px-5 py-4">
          <h2 id="agenda-title" class="text-[15px]">Agenda de hoje</h2>
          <RouterLink to="/tarefas" class="text-xs text-muted hover:text-brand">
            Ver todas as tarefas
          </RouterLink>
        </header>
        <div v-if="isPending" class="space-y-2 p-4">
          <SkeletonBlock v-for="i in 3" :key="i" class="h-11" />
        </div>
        <TaskList v-else-if="today?.agenda.length" :items="today.agenda" />
        <EmptyState
          v-else
          :icon="CalendarCheck"
          title="Nada para hoje"
          description="Tarefas com prazo para hoje ou atrasadas aparecem aqui."
        >
          <BaseButton variant="secondary" size="sm" @click="ui.openCreate('task')">
            <ListPlus class="size-4" aria-hidden="true" /> Criar tarefa
          </BaseButton>
        </EmptyState>
      </section>

      <div class="space-y-6">
        <section v-if="google.data.value?.connected" class="card" aria-labelledby="gcal-title">
          <header class="flex items-center justify-between border-b border-border px-5 py-4">
            <h2 id="gcal-title" class="text-[15px]">Google Agenda</h2>
            <a
              href="https://calendar.google.com"
              target="_blank"
              rel="noopener"
              class="text-xs text-muted hover:text-brand"
              >Abrir agenda</a
            >
          </header>
          <ul class="p-2">
            <li
              v-for="e in events.data.value ?? []"
              :key="e.id"
              class="flex items-center gap-3 rounded-md px-3 py-2"
            >
              <span class="w-14 shrink-0 text-xs tabular-nums text-muted">{{ eventTime(e) }}</span>
              <a
                :href="e.html_link"
                target="_blank"
                rel="noopener"
                class="min-w-0 flex-1 truncate text-sm hover:underline"
                >{{ e.summary }}</a
              >
              <a
                v-if="e.meet_link"
                :href="e.meet_link"
                target="_blank"
                rel="noopener"
                class="rounded-md p-1 text-muted hover:bg-surface-muted hover:text-fg"
                :aria-label="`Entrar no Meet: ${e.summary}`"
              >
                <Video class="size-4" aria-hidden="true" />
              </a>
            </li>
            <li
              v-if="events.isSuccess.value && !events.data.value.length"
              class="px-3 py-6 text-center text-sm text-muted"
            >
              Nenhum compromisso hoje.
            </li>
          </ul>
        </section>

        <section class="card" aria-labelledby="recent-title">
          <header class="flex items-center justify-between border-b border-border px-5 py-4">
            <h2 id="recent-title" class="text-[15px]">Contatos recentes</h2>
            <RouterLink to="/contatos" class="text-xs text-muted hover:text-brand"
              >Ver todos</RouterLink
            >
          </header>
          <ul v-auto-animate class="p-2">
            <li v-for="c in today?.recent_contacts ?? []" :key="c.id">
              <RouterLink
                :to="`/contatos/${c.id}`"
                class="flex items-center gap-3 rounded-md px-3 py-2 transition-colors duration-fast hover:bg-surface"
              >
                <UserAvatar :name="c.name" size="sm" />
                <span class="min-w-0 flex-1">
                  <span class="block truncate text-sm">{{ c.name }}</span>
                  <span class="block truncate text-xs text-muted">
                    {{ c.company?.name ?? '' }} {{ c.company ? '·' : '' }}
                    {{ timeAgo(c.created_at) }}
                  </span>
                </span>
                <StatusBadge :tone="CONTACT_STATUS[c.status]?.tone">
                  {{ CONTACT_STATUS[c.status]?.label }}
                </StatusBadge>
              </RouterLink>
            </li>
            <li
              v-if="!isPending && !today?.recent_contacts.length"
              class="px-3 py-6 text-center text-sm text-muted"
            >
              Nenhum contato ainda.
            </li>
          </ul>
        </section>

        <section class="card" aria-labelledby="roadmap-title">
          <header class="border-b border-border px-5 py-4">
            <h2 id="roadmap-title" class="text-[15px]">Implantação do CRM</h2>
          </header>
          <ul class="space-y-1 p-3">
            <li
              v-for="step in roadmap"
              :key="step.label"
              class="flex items-start gap-3 rounded-md px-2 py-2"
            >
              <CircleCheck
                v-if="step.done"
                class="mt-px size-[18px] shrink-0 text-success"
                aria-hidden="true"
              />
              <Circle
                v-else
                class="mt-px size-[18px] shrink-0 text-border-strong"
                aria-hidden="true"
              />
              <span class="flex-1 text-sm" :class="step.done ? 'text-muted' : 'text-fg'">{{
                step.label
              }}</span>
              <StatusBadge v-if="step.done" tone="success">Pronto</StatusBadge>
              <StatusBadge v-else>Fase {{ step.phase }}</StatusBadge>
            </li>
          </ul>
        </section>
      </div>
    </div>
  </div>
</template>
