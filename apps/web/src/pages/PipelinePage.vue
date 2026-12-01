<script setup>
import { refDebounced } from '@vueuse/core'
import { useQuery } from '@tanstack/vue-query'
import { Download, ExternalLink, Plus, Search, Settings2 } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import DataTable from '@/components/ui/DataTable.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import SlideOver from '@/components/ui/SlideOver.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { usePipelines } from '@/composables/usePipelines'
import ForecastView from '@/features/pipeline/ForecastView.vue'
import KanbanBoard from '@/features/pipeline/KanbanBoard.vue'
import OpportunityDetail from '@/features/pipeline/OpportunityDetail.vue'
import { opportunitiesApi } from '@/lib/crm'
import { OPP_STATUS, formatBRL, formatDate, timeAgo } from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const route = useRoute()
const router = useRouter()
const { pipelines, current, select } = usePipelines()

const VIEWS = [
  { key: 'kanban', label: 'Kanban' },
  { key: 'lista', label: 'Lista' },
  { key: 'previsao', label: 'Previsão' },
]
const view = computed(() => route.query.visao ?? 'kanban')
const setView = (v) =>
  router.replace({ query: { ...route.query, visao: v === 'kanban' ? undefined : v } })

const search = ref('')
const q = refDebounced(search, 250)
const status = ref('') // lista: '', open, won, lost
const sort = ref('-created_at')

const params = computed(() => ({
  pipeline_id: current.value?.id,
  q: q.value,
  ...(view.value === 'lista' ? { status: status.value, sort: sort.value } : {}),
}))
const queryKey = computed(() => ['opportunities', 'list', params.value])
const list = useQuery({
  queryKey,
  queryFn: () => opportunitiesApi.list(params.value),
  enabled: computed(() => Boolean(current.value) && view.value !== 'previsao'),
})

const openId = computed(() => route.query.id ?? null)
const openOpp = (o) => router.replace({ query: { ...route.query, id: o.id } })
function closePanel() {
  const { id: _id, ...rest } = route.query
  router.replace({ query: rest })
}

const columns = [
  { key: 'title', label: 'Oportunidade', sortKey: 'title' },
  { key: 'stage', label: 'Etapa' },
  { key: 'value', label: 'Valor', sortKey: 'value', class: 'text-right' },
  { key: 'mrr', label: 'Mensal', class: 'text-right' },
  { key: 'expected_close_date', label: 'Previsão', sortKey: 'expected_close_date' },
  { key: 'owner', label: 'Responsável', class: 'hidden xl:table-cell' },
  { key: 'created_at', label: 'Criada', sortKey: 'created_at', class: 'hidden xl:table-cell' },
]
const selected = ref([])

function exportCsv() {
  window.location.href = opportunitiesApi.exportUrl({
    pipeline_id: current.value?.id,
    q: q.value,
    status: status.value,
  })
}
</script>

<template>
  <div class="page !max-w-none">
    <header class="mb-5 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Pipeline</h1>
        <div
          v-if="pipelines.length > 1"
          class="mt-2 flex flex-wrap gap-1"
          role="tablist"
          aria-label="Pipelines"
        >
          <button
            v-for="p in pipelines"
            :key="p.id"
            type="button"
            role="tab"
            :aria-selected="p.id === current?.id"
            class="h-8 rounded-full border px-3 text-[13px] transition-colors duration-fast"
            :class="
              p.id === current?.id
                ? 'border-brand bg-brand-soft text-brand-fg'
                : 'border-border text-muted hover:text-fg'
            "
            @click="select(p.id)"
          >
            {{ p.name }}
          </button>
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <div
          class="flex rounded-md border border-border p-0.5"
          role="tablist"
          aria-label="Visualização"
        >
          <button
            v-for="v in VIEWS"
            :key="v.key"
            type="button"
            role="tab"
            :aria-selected="view === v.key"
            class="h-7 rounded px-3 text-[13px] transition-colors duration-fast"
            :class="view === v.key ? 'bg-surface-muted text-fg' : 'text-muted hover:text-fg'"
            @click="setView(v.key)"
          >
            {{ v.label }}
          </button>
        </div>
        <BaseButton
          variant="ghost"
          size="sm"
          @click="router.push('/configuracoes?secao=pipelines')"
        >
          <Settings2 class="size-4" aria-hidden="true" /> Etapas
        </BaseButton>
        <BaseButton size="sm" @click="ui.openCreate('opportunity', { pipeline_id: current?.id })">
          <Plus class="size-4" aria-hidden="true" /> Nova oportunidade
        </BaseButton>
      </div>
    </header>

    <div v-if="view !== 'previsao'" class="mb-4 flex flex-wrap items-center gap-2">
      <label class="relative min-w-[220px] flex-1 sm:max-w-sm">
        <span class="sr-only">Buscar oportunidades</span>
        <Search
          class="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle"
          aria-hidden="true"
        />
        <input
          v-model="search"
          type="search"
          placeholder="Título, cliente, produto…"
          class="h-9 w-full rounded-md border border-border bg-bg pl-9 pr-3 text-sm font-light placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
        />
      </label>
      <template v-if="view === 'lista'">
        <div class="flex gap-1" role="group" aria-label="Situação">
          <button
            v-for="[key, label] in [
              ['', 'Todas'],
              ['open', 'Abertas'],
              ['won', 'Ganhas'],
              ['lost', 'Perdidas'],
            ]"
            :key="key"
            type="button"
            :aria-pressed="status === key"
            class="h-8 rounded-full border px-3 text-[13px]"
            :class="
              status === key
                ? 'border-brand bg-brand-soft text-brand-fg'
                : 'border-border text-muted hover:text-fg'
            "
            @click="status = key"
          >
            {{ label }}
          </button>
        </div>
        <BaseButton variant="secondary" size="sm" class="ml-auto" @click="exportCsv">
          <Download class="size-4" aria-hidden="true" /> Exportar
        </BaseButton>
      </template>
    </div>

    <div v-if="!current || (view === 'kanban' && list.isPending.value)" class="flex gap-3">
      <SkeletonBlock v-for="i in 5" :key="i" class="h-72 w-[256px] shrink-0" />
    </div>
    <KanbanBoard
      v-else-if="view === 'kanban'"
      :pipeline="current"
      :opportunities="list.data.value ?? []"
      :query-key="queryKey"
      @open="openOpp"
    />
    <DataTable
      v-else-if="view === 'lista'"
      v-model:selected="selected"
      v-model:sort="sort"
      :rows="(list.data.value ?? []).map((o) => ({ ...o, name: o.title }))"
      :columns="columns"
      :loading="list.isPending.value"
      aria-label="Lista de oportunidades"
      @row-click="openOpp"
    >
      <template #cell-title="{ row }">
        <p class="font-normal text-fg">{{ row.title }}</p>
        <p class="text-xs text-muted">{{ row.company?.name ?? row.contact?.name ?? '' }}</p>
      </template>
      <template #cell-stage="{ row }">
        <div class="flex flex-wrap gap-1">
          <StatusBadge :tone="row.stage.color">{{ row.stage.name }}</StatusBadge>
          <StatusBadge v-if="row.status !== 'open'" :tone="OPP_STATUS[row.status].tone">
            {{ OPP_STATUS[row.status].label }}
          </StatusBadge>
        </div>
      </template>
      <template #cell-value="{ row }"
        ><span class="tabular-nums">{{ formatBRL(row.value) }}</span></template
      >
      <template #cell-mrr="{ row }"
        ><span class="tabular-nums">{{ formatBRL(row.mrr) }}</span></template
      >
      <template #cell-expected_close_date="{ row }">
        <span class="text-muted">{{ formatDate(row.expected_close_date) }}</span>
      </template>
      <template #cell-owner="{ row }"
        ><span class="text-muted">{{ row.owner?.name }}</span></template
      >
      <template #cell-created_at="{ row }"
        ><span class="text-muted">{{ timeAgo(row.created_at) }}</span></template
      >
      <template #empty>
        <p class="px-4 py-10 text-center text-sm text-muted">Nenhuma oportunidade.</p>
      </template>
    </DataTable>
    <ForecastView v-else :pipeline-id="current.id" />

    <SlideOver :open="Boolean(openId)" title="Oportunidade" @close="closePanel">
      <template #actions>
        <RouterLink
          v-if="openId"
          :to="`/pipeline/${openId}`"
          class="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[13px] text-muted hover:bg-surface-muted hover:text-fg"
        >
          <ExternalLink class="size-3.5" aria-hidden="true" /> Abrir página
        </RouterLink>
      </template>
      <OpportunityDetail v-if="openId" :id="openId" compact @deleted="closePanel" />
    </SlideOver>
  </div>
</template>
