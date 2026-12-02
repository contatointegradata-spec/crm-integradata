<script setup>
/**
 * Relatórios comerciais: origem dos leads, funil (conversão e tempo por etapa), desempenho por
 * responsável e receita prevista x realizada. Tudo exportável em CSV.
 */
import { useQuery } from '@tanstack/vue-query'
import { Download } from 'lucide-vue-next'
import { computed, reactive } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import RevenueChart from '@/features/contracts/RevenueChart.vue'
import { downloadCsv } from '@/lib/csv'
import { dashboardApi, pipelinesApi, reportsApi } from '@/lib/crm'
import { formatBRL, toDateOnly } from '@/lib/format'

const PRESETS = [
  { value: '7', label: 'Últimos 7 dias' },
  { value: '30', label: 'Últimos 30 dias' },
  { value: '90', label: 'Últimos 90 dias' },
  { value: 'month', label: 'Este mês' },
  { value: 'custom', label: 'Personalizado' },
]

const filters = reactive({ preset: '30', date_from: '', date_to: '', pipeline_id: null })
const period = computed(() => {
  const today = new Date()
  if (filters.preset === 'custom') return { date_from: filters.date_from, date_to: filters.date_to }
  if (filters.preset === 'month') {
    return {
      date_from: toDateOnly(new Date(today.getFullYear(), today.getMonth(), 1)),
      date_to: toDateOnly(today),
    }
  }
  const from = new Date(today)
  from.setDate(from.getDate() - Number(filters.preset) + 1)
  return { date_from: toDateOnly(from), date_to: toDateOnly(today) }
})
const params = computed(() => ({ ...period.value, pipeline_id: filters.pipeline_id }))

const pipelines = useQuery({ queryKey: ['pipelines'], queryFn: () => pipelinesApi.list() })
const pipelineOptions = computed(() =>
  (pipelines.data.value ?? []).map((p) => ({ value: p.id, label: p.name })),
)
const report = useQuery({
  queryKey: computed(() => ['reports', params.value]),
  queryFn: () => reportsApi(params.value),
})
const summary = useQuery({ queryKey: ['dashboard', 'summary'], queryFn: dashboardApi })
const r = computed(() => report.data.value)

const maxReached = computed(() => Math.max(1, ...(r.value?.funnel ?? []).map((s) => s.reached)))
const pct = (v) => (v === null || v === undefined ? '—' : `${v.toLocaleString('pt-BR')}%`)
const days = (v) => (v === null || v === undefined ? '—' : `${v.toLocaleString('pt-BR')} d`)

function exportCsv() {
  const x = r.value
  if (!x) return
  const rows = [
    [`Relatório comercial ${x.date_from} a ${x.date_to}`],
    [],
    ['Resumo'],
    ['Leads novos', x.new_leads],
    ['Oportunidades novas', x.new_opportunities],
    ['Ganhas', x.won],
    ['Valor ganho (R$)', x.won_value],
    ['Perdidas', x.lost],
    ['Taxa de ganho (%)', x.win_rate ?? ''],
    [],
    ['Origem', 'Leads', 'Oportunidades', 'Ganhas', 'Valor ganho (R$)'],
    ...x.by_source.map((s) => [s.source, s.leads, s.opportunities, s.won, s.won_value]),
    [],
    [`Funil: ${x.pipeline_name ?? ''}`],
    ['Etapa', 'Chegaram', 'Conversão (%)', 'Abertas agora', 'Valor aberto (R$)', 'Dias na etapa'],
    ...x.funnel.map((s) => [
      s.name,
      s.reached,
      s.conversion ?? '',
      s.open_now,
      s.open_value,
      s.avg_days ?? '',
    ]),
    [],
    [
      'Responsável',
      'Abertas',
      'Valor aberto (R$)',
      'Ganhas',
      'Valor ganho (R$)',
      'Perdidas',
      'Taxa de ganho (%)',
    ],
    ...x.by_owner.map((o) => [
      o.name,
      o.open,
      o.open_value,
      o.won,
      o.won_value,
      o.lost,
      o.win_rate ?? '',
    ]),
  ]
  downloadCsv(`relatorio-${x.date_from}-a-${x.date_to}.csv`, rows)
}
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Relatórios</h1>
        <p class="mt-1 text-sm text-muted">
          De onde vêm os leads, onde o funil trava e quem converte.
        </p>
      </div>
      <BaseButton variant="secondary" :disabled="!r" @click="exportCsv">
        <Download class="size-4" aria-hidden="true" />
        Exportar CSV
      </BaseButton>
    </header>

    <div class="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <BaseSelect v-model="filters.preset" label="Período" :options="PRESETS" />
      <template v-if="filters.preset === 'custom'">
        <BaseInput v-model="filters.date_from" label="De" type="date" />
        <BaseInput v-model="filters.date_to" label="Até" type="date" />
      </template>
      <BaseSelect
        v-model="filters.pipeline_id"
        label="Pipeline do funil"
        :options="pipelineOptions"
        placeholder="Principal"
      />
    </div>

    <div v-if="report.isPending.value" class="grid gap-3 md:grid-cols-4">
      <SkeletonBlock v-for="i in 4" :key="i" class="h-24" />
    </div>
    <p v-else-if="report.isError.value" class="text-sm text-danger-fg">
      Não foi possível carregar o relatório.
    </p>
    <template v-else-if="r">
      <dl class="mb-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <div class="card p-4">
          <dt class="text-xs text-muted">Leads novos</dt>
          <dd class="mt-1 text-2xl font-light">{{ r.new_leads }}</dd>
        </div>
        <div class="card p-4">
          <dt class="text-xs text-muted">Oportunidades novas</dt>
          <dd class="mt-1 text-2xl font-light">{{ r.new_opportunities }}</dd>
        </div>
        <div class="card p-4">
          <dt class="text-xs text-muted">Ganhas</dt>
          <dd class="mt-1 text-2xl font-light">{{ r.won }}</dd>
        </div>
        <div class="card p-4">
          <dt class="text-xs text-muted">Valor ganho</dt>
          <dd class="mt-1 text-2xl font-light">{{ formatBRL(r.won_value) }}</dd>
        </div>
        <div class="card p-4">
          <dt class="text-xs text-muted">Taxa de ganho</dt>
          <dd class="mt-1 text-2xl font-light">{{ pct(r.win_rate) }}</dd>
        </div>
      </dl>

      <div class="grid gap-6 xl:grid-cols-2">
        <section aria-labelledby="funnel-title" class="card p-4">
          <h2 id="funnel-title" class="mb-1 text-[15px] font-normal">
            Funil · {{ r.pipeline_name ?? '—' }}
          </h2>
          <p class="mb-4 text-xs text-muted">
            Oportunidades criadas no período que passaram por cada etapa, conversão em relação à
            etapa anterior e tempo médio que ficaram nela.
          </p>
          <ol class="space-y-3">
            <li v-for="s in r.funnel" :key="s.stage_id" class="text-sm">
              <div class="mb-1 flex items-baseline justify-between gap-3">
                <span>{{ s.name }}</span>
                <span class="text-xs text-muted">
                  {{ s.reached
                  }}<template v-if="s.kind !== 'lost'"> · conv. {{ pct(s.conversion) }}</template> ·
                  {{ days(s.avg_days) }}
                </span>
              </div>
              <div class="h-2 overflow-hidden rounded-full bg-surface-muted" aria-hidden="true">
                <div
                  class="h-full rounded-full transition-[width] duration-base"
                  :class="
                    s.kind === 'lost' ? 'bg-danger' : s.kind === 'won' ? 'bg-success' : 'bg-brand'
                  "
                  :style="{ width: `${(s.reached / maxReached) * 100}%` }"
                />
              </div>
              <p v-if="s.open_now" class="mt-0.5 text-xs text-muted">
                {{ s.open_now }} aberta(s) agora · {{ formatBRL(s.open_value) }}
              </p>
            </li>
          </ol>
        </section>

        <section aria-labelledby="source-title" class="card overflow-x-auto p-4">
          <h2 id="source-title" class="mb-3 text-[15px] font-normal">Origem dos leads</h2>
          <table class="w-full text-sm">
            <thead class="text-left text-xs text-muted">
              <tr>
                <th class="py-2 font-normal">Origem</th>
                <th class="py-2 text-right font-normal">Leads</th>
                <th class="py-2 text-right font-normal">Oport.</th>
                <th class="py-2 text-right font-normal">Ganhas</th>
                <th class="py-2 text-right font-normal">Valor ganho</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-for="s in r.by_source" :key="s.source">
                <td class="py-2">{{ s.source }}</td>
                <td class="py-2 text-right tabular-nums">{{ s.leads }}</td>
                <td class="py-2 text-right tabular-nums">{{ s.opportunities }}</td>
                <td class="py-2 text-right tabular-nums">{{ s.won }}</td>
                <td class="py-2 text-right tabular-nums">{{ formatBRL(s.won_value) }}</td>
              </tr>
              <tr v-if="!r.by_source.length">
                <td colspan="5" class="py-4 text-center text-muted">Sem dados no período.</td>
              </tr>
            </tbody>
          </table>
        </section>

        <section aria-labelledby="owner-title" class="card overflow-x-auto p-4">
          <h2 id="owner-title" class="mb-3 text-[15px] font-normal">Por responsável</h2>
          <table class="w-full text-sm">
            <thead class="text-left text-xs text-muted">
              <tr>
                <th class="py-2 font-normal">Responsável</th>
                <th class="py-2 text-right font-normal">Abertas</th>
                <th class="py-2 text-right font-normal">Ganhas</th>
                <th class="py-2 text-right font-normal">Perdidas</th>
                <th class="py-2 text-right font-normal">Taxa</th>
                <th class="py-2 text-right font-normal">Valor ganho</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-for="o in r.by_owner" :key="o.owner_id ?? 'none'">
                <td class="py-2">{{ o.name }}</td>
                <td class="py-2 text-right tabular-nums">{{ o.open }}</td>
                <td class="py-2 text-right tabular-nums">{{ o.won }}</td>
                <td class="py-2 text-right tabular-nums">{{ o.lost }}</td>
                <td class="py-2 text-right tabular-nums">{{ pct(o.win_rate) }}</td>
                <td class="py-2 text-right tabular-nums">{{ formatBRL(o.won_value) }}</td>
              </tr>
            </tbody>
          </table>
        </section>

        <section aria-labelledby="revenue-title" class="card p-4">
          <h2 id="revenue-title" class="mb-3 text-[15px] font-normal">
            Receita prevista x realizada
          </h2>
          <RevenueChart v-if="summary.data.value" :months="summary.data.value.revenue_by_month" />
        </section>
      </div>
    </template>
  </div>
</template>
