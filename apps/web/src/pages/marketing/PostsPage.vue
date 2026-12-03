<script setup>
/**
 * Publicações orgânicas no Facebook e no Instagram: rascunhos, agendadas (o CRM publica no
 * horário) e publicadas, com as métricas de cada post. Visão em lista ou calendário do mês.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import {
  BarChart3,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  List,
  Pencil,
  Plus,
  Send,
  Trash2,
} from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import PostComposer from '@/features/marketing/PostComposer.vue'
import { useMarketingAccounts } from '@/composables/useMarketingAccounts'
import { marketingApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'

const STATUS = {
  draft: { label: 'Rascunho', tone: 'neutral' },
  scheduled: { label: 'Agendada', tone: 'info' },
  publishing: { label: 'Publicando', tone: 'warning' },
  published: { label: 'Publicada', tone: 'success' },
  partial: { label: 'Publicada em parte', tone: 'warning' },
  error: { label: 'Erro', tone: 'danger' },
}
const FILTERS = [
  { value: null, label: 'Todas' },
  { value: 'scheduled', label: 'Agendadas' },
  { value: 'draft', label: 'Rascunhos' },
  { value: 'published', label: 'Publicadas' },
  { value: 'error', label: 'Com erro' },
]
const CHANNEL = { facebook: 'Facebook', instagram: 'Instagram' }

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const conn = useQuery({ queryKey: ['marketing', 'connection'], queryFn: marketingApi.connection })
const filter = ref(null)
const view = ref('list')
const posts = useQuery({
  queryKey: ['marketing', 'posts'],
  queryFn: () => marketingApi.posts({ limit: 300 }),
  enabled: () => !!conn.data.value?.connected,
  refetchInterval: 30_000, // agendadas mudam de status sozinhas (worker)
})
const filtered = computed(() =>
  (posts.data.value ?? []).filter((p) => !filter.value || p.status === filter.value),
)
const invalidate = () => qc.invalidateQueries({ queryKey: ['marketing', 'posts'] })

const composerOpen = ref(false)
const editing = ref(null)
function openComposer(post = null) {
  editing.value = post
  composerOpen.value = true
}
function onSaved() {
  composerOpen.value = false
  invalidate()
}

const remove = useMutation({
  mutationFn: (id) => marketingApi.removePost(id),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})
async function askRemove(p) {
  const ok = await confirm({
    title: 'Excluir esta publicação?',
    message: p.status === 'scheduled' ? 'O agendamento é cancelado.' : 'O rascunho é apagado.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(p.id)
}
const metrics = useMutation({
  mutationFn: (id) => marketingApi.postMetrics(id),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})
const retry = useMutation({
  mutationFn: (p) =>
    marketingApi.updatePost(p.id, {
      caption: p.caption,
      media_ids: p.media_ids,
      channels: p.channels,
      action: 'publish',
    }),
  onSuccess: (p) => {
    invalidate()
    if (p.status === 'published') toast.success('Publicado!')
    else toast.error('Ainda com erro: veja o card')
  },
  onError: (err) => toast.error(errorMessage(err)),
})

function metricLine(p) {
  const ig = p.metrics?.instagram
  const fb = p.metrics?.facebook
  const parts = []
  if (ig)
    parts.push(
      `IG: ${ig.reach ?? 0} alcance · ${ig.likes ?? 0} curtidas · ${ig.comments ?? 0} coment. · ${ig.saved ?? 0} salvos`,
    )
  if (fb)
    parts.push(
      `FB: ${fb.reactions ?? 0} reações · ${fb.comments ?? 0} coment. · ${fb.shares ?? 0} compart.`,
    )
  return parts
}

// Calendário do mês
const month = ref(new Date(new Date().getFullYear(), new Date().getMonth(), 1))
const monthLabel = computed(() => {
  const s = month.value.toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' })
  return s.charAt(0).toUpperCase() + s.slice(1) // "Dezembro de 2026"
})
function shiftMonth(delta) {
  month.value = new Date(month.value.getFullYear(), month.value.getMonth() + delta, 1)
}
const calendar = computed(() => {
  const first = month.value
  const start = new Date(first)
  start.setDate(1 - first.getDay()) // começa no domingo
  const byDay = {}
  for (const p of posts.data.value ?? []) {
    const when = p.scheduled_at ?? p.published_at
    if (!when) continue
    const key = new Date(when).toDateString()
    ;(byDay[key] ??= []).push(p)
  }
  return Array.from({ length: 42 }, (_, i) => {
    const d = new Date(start)
    d.setDate(start.getDate() + i)
    return {
      date: d,
      inMonth: d.getMonth() === first.getMonth(),
      today: d.toDateString() === new Date().toDateString(),
      posts: byDay[d.toDateString()] ?? [],
    }
  })
})
const WEEKDAYS = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb']
// Conta escolhida no topo (Integradata ou cliente de tráfego)
const { connectRoute } = useMarketingAccounts()
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Publicações</h1>
        <p class="mt-1 text-sm text-muted">
          Publique e agende no Facebook e no Instagram. O CRM publica sozinho no horário marcado.
        </p>
      </div>
      <BaseButton v-if="conn.data.value?.page_id" @click="openComposer()">
        <Plus class="size-4" aria-hidden="true" />
        Nova publicação
      </BaseButton>
    </header>

    <div v-if="conn.isPending.value" class="space-y-3">
      <SkeletonBlock v-for="i in 3" :key="i" class="h-24" />
    </div>
    <div v-else-if="!conn.data.value?.connected || !conn.data.value?.page_id" class="card">
      <EmptyState
        :icon="CalendarDays"
        title="Conecte a Página do Facebook"
        description="Para publicar, conecte a Meta e escolha a Página (e o Instagram ligado a ela)."
      >
        <RouterLink
          :to="connectRoute"
          class="inline-flex h-9 items-center rounded-md bg-brand px-4 text-sm text-white hover:bg-brand-hover"
        >
          Configurar
        </RouterLink>
      </EmptyState>
    </div>

    <template v-else>
      <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap gap-1" role="group" aria-label="Filtrar por situação">
          <button
            v-for="f in FILTERS"
            :key="String(f.value)"
            type="button"
            class="rounded-md px-3 py-1.5 text-sm transition-colors duration-fast"
            :class="
              filter === f.value
                ? 'bg-brand-soft text-brand-fg'
                : 'text-muted hover:bg-surface-muted hover:text-fg'
            "
            :aria-pressed="filter === f.value"
            @click="filter = f.value"
          >
            {{ f.label }}
          </button>
        </div>
        <div class="flex gap-1" role="group" aria-label="Modo de visualização">
          <button
            type="button"
            class="rounded-md p-2"
            :class="
              view === 'list' ? 'bg-brand-soft text-brand-fg' : 'text-muted hover:bg-surface-muted'
            "
            aria-label="Lista"
            :aria-pressed="view === 'list'"
            @click="view = 'list'"
          >
            <List class="size-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="rounded-md p-2"
            :class="
              view === 'calendar'
                ? 'bg-brand-soft text-brand-fg'
                : 'text-muted hover:bg-surface-muted'
            "
            aria-label="Calendário"
            :aria-pressed="view === 'calendar'"
            @click="view = 'calendar'"
          >
            <CalendarDays class="size-4" aria-hidden="true" />
          </button>
        </div>
      </div>

      <p v-if="posts.isPending.value" class="text-sm text-muted">Carregando…</p>

      <!-- Calendário -->
      <section v-else-if="view === 'calendar'" class="card p-4" aria-label="Calendário">
        <div class="mb-3 flex items-center justify-between">
          <button
            type="button"
            class="rounded-md p-1.5 hover:bg-surface-muted"
            aria-label="Mês anterior"
            @click="shiftMonth(-1)"
          >
            <ChevronLeft class="size-4" aria-hidden="true" />
          </button>
          <h2 class="text-[15px] font-normal">{{ monthLabel }}</h2>
          <button
            type="button"
            class="rounded-md p-1.5 hover:bg-surface-muted"
            aria-label="Próximo mês"
            @click="shiftMonth(1)"
          >
            <ChevronRight class="size-4" aria-hidden="true" />
          </button>
        </div>
        <div
          class="grid grid-cols-7 gap-px overflow-hidden rounded-md border border-border bg-border text-xs"
        >
          <div v-for="w in WEEKDAYS" :key="w" class="bg-surface px-2 py-1.5 text-center text-muted">
            {{ w }}
          </div>
          <div
            v-for="cell in calendar"
            :key="cell.date.toISOString()"
            class="min-h-24 bg-bg p-1.5"
            :class="!cell.inMonth && 'bg-surface text-subtle'"
          >
            <p class="mb-1 text-right" :class="cell.today && 'font-medium text-brand-fg'">
              {{ cell.date.getDate() }}
            </p>
            <button
              v-for="p in cell.posts"
              :key="p.id"
              type="button"
              class="mb-1 block w-full truncate rounded px-1.5 py-0.5 text-left"
              :class="{
                'bg-info-soft text-info-fg': p.status === 'scheduled',
                'bg-success-soft text-success-fg': p.status === 'published',
                'bg-danger-soft text-danger-fg': ['error', 'partial'].includes(p.status),
                'bg-surface-muted': p.status === 'draft',
              }"
              :title="p.caption"
              @click="['draft', 'scheduled', 'error'].includes(p.status) && openComposer(p)"
            >
              {{
                new Date(p.scheduled_at ?? p.published_at).toLocaleTimeString('pt-BR', {
                  hour: '2-digit',
                  minute: '2-digit',
                })
              }}
              {{ p.caption || 'Sem texto' }}
            </button>
          </div>
        </div>
      </section>

      <!-- Lista -->
      <div v-else-if="!filtered.length" class="card">
        <EmptyState
          :icon="CalendarDays"
          title="Nada por aqui"
          description="Crie uma publicação para começar."
        />
      </div>
      <ul v-else class="space-y-3">
        <li v-for="p in filtered" :key="p.id" class="card flex gap-4 p-4">
          <img
            v-if="p.media.length"
            :src="p.media[0].url"
            alt=""
            class="size-20 shrink-0 rounded-md object-cover"
          />
          <div class="min-w-0 flex-1 space-y-1.5">
            <div class="flex flex-wrap items-center gap-2 text-sm">
              <StatusBadge :tone="STATUS[p.status]?.tone">{{
                STATUS[p.status]?.label
              }}</StatusBadge>
              <span class="text-muted">{{ p.channels.map((c) => CHANNEL[c]).join(' + ') }}</span>
              <span v-if="p.media.length > 1" class="text-muted"
                >· carrossel ({{ p.media.length }})</span
              >
              <span class="text-xs text-muted">
                <template v-if="p.status === 'scheduled'"
                  >· {{ formatDateTime(p.scheduled_at) }}</template
                >
                <template v-else-if="p.published_at"
                  >· {{ formatDateTime(p.published_at) }}</template
                >
              </span>
            </div>
            <p class="line-clamp-2 whitespace-pre-wrap text-sm">{{ p.caption || 'Sem texto' }}</p>
            <p v-for="(msg, ch) in p.errors" :key="ch" class="text-xs text-danger-fg">
              {{ CHANNEL[ch] ?? ch }}: {{ msg }}
            </p>
            <p v-for="line in metricLine(p)" :key="line" class="text-xs text-muted">{{ line }}</p>
            <div class="flex flex-wrap gap-3 text-xs">
              <a
                v-for="(url, ch) in p.permalinks"
                :key="ch"
                :href="url"
                target="_blank"
                rel="noopener"
                class="inline-flex items-center gap-1 text-brand-fg hover:underline"
              >
                Ver no {{ CHANNEL[ch] }} <ExternalLink class="size-3" aria-hidden="true" />
              </a>
            </div>
          </div>
          <div class="flex shrink-0 flex-col items-end gap-1">
            <button
              v-if="['draft', 'scheduled', 'error'].includes(p.status)"
              type="button"
              class="rounded-md p-2 text-muted hover:bg-surface-muted hover:text-fg"
              aria-label="Editar publicação"
              @click="openComposer(p)"
            >
              <Pencil class="size-4" aria-hidden="true" />
            </button>
            <button
              v-if="['error', 'partial'].includes(p.status)"
              type="button"
              class="rounded-md p-2 text-muted hover:bg-surface-muted hover:text-fg"
              aria-label="Tentar publicar de novo"
              @click="retry.mutate(p)"
            >
              <Send class="size-4" aria-hidden="true" />
            </button>
            <button
              v-if="['published', 'partial'].includes(p.status)"
              type="button"
              class="rounded-md p-2 text-muted hover:bg-surface-muted hover:text-fg"
              aria-label="Atualizar métricas"
              @click="metrics.mutate(p.id)"
            >
              <BarChart3 class="size-4" aria-hidden="true" />
            </button>
            <button
              v-if="['draft', 'scheduled', 'error'].includes(p.status)"
              type="button"
              class="rounded-md p-2 text-muted hover:bg-surface-muted hover:text-danger-fg"
              aria-label="Excluir publicação"
              @click="askRemove(p)"
            >
              <Trash2 class="size-4" aria-hidden="true" />
            </button>
          </div>
        </li>
      </ul>
    </template>

    <PostComposer
      :open="composerOpen"
      :post="editing"
      :connection="conn.data.value"
      @close="composerOpen = false"
      @saved="onSaved"
    />
  </div>
</template>
