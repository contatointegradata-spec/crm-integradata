<script setup>
/** Previsão (forecast): total x ponderado pela probabilidade de cada etapa, por mês e por etapa. */
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'

import ColumnChart from '@/components/ui/ColumnChart.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { opportunitiesApi } from '@/lib/crm'
import { formatBRL, monthLabel } from '@/lib/format'

const props = defineProps({ pipelineId: { type: String, required: true } })

const { data: fc, isPending } = useQuery({
  queryKey: computed(() => ['forecast', props.pipelineId]),
  queryFn: () => opportunitiesApi.forecast(props.pipelineId),
})

const metrics = computed(() =>
  fc.value
    ? [
        {
          label: 'Em aberto',
          value: formatBRL(fc.value.open_value),
          hint: `${fc.value.open_count} oportunidade(s)`,
        },
        {
          label: 'Ponderado',
          value: formatBRL(fc.value.weighted_value),
          hint: 'valor × probabilidade da etapa',
        },
        {
          label: 'Recorrente em aberto',
          value: `${formatBRL(fc.value.open_mrr)}/mês`,
          hint: `ponderado ${formatBRL(fc.value.weighted_mrr)}/mês`,
        },
        {
          label: 'Ganho no mês',
          value: formatBRL(fc.value.won_this_month_value),
          hint: `+ ${formatBRL(fc.value.won_this_month_mrr)}/mês`,
        },
      ]
    : [],
)
const months = computed(() => (fc.value?.by_month ?? []).slice(0, 12))
const maxStage = computed(() =>
  Math.max(1, ...(fc.value?.by_stage ?? []).map((s) => Number(s.value))),
)
</script>

<template>
  <div v-if="isPending" class="space-y-4">
    <SkeletonBlock class="h-24" />
    <SkeletonBlock class="h-56" />
  </div>
  <div v-else-if="fc" class="space-y-6">
    <section aria-label="Totais" class="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <div v-for="m in metrics" :key="m.label" class="card p-4">
        <p class="text-[13px] text-muted">{{ m.label }}</p>
        <p class="mt-2 text-2xl font-light tabular-nums tracking-display">{{ m.value }}</p>
        <p class="mt-1 text-xs text-muted">{{ m.hint }}</p>
      </div>
    </section>

    <div class="grid gap-6 lg:grid-cols-[1fr_380px]">
      <section class="card p-5" aria-labelledby="fc-month">
        <h2 id="fc-month" class="mb-4 text-[15px]">Previsão por mês de fechamento</h2>
        <ColumnChart
          v-if="months.length"
          :categories="months.map((m) => ({ key: m.month, label: monthLabel(m.month) }))"
          :series="[
            { name: 'Total', values: months.map((m) => Number(m.value)) },
            { name: 'Ponderado', values: months.map((m) => Number(m.weighted_value)) },
          ]"
          :format="(v) => formatBRL(v)"
          :format-axis="(v) => formatBRL(v, { compact: true })"
          aria-label="Valor previsto por mês: total e ponderado pela probabilidade"
        />
        <p v-else class="py-10 text-center text-sm text-muted">
          Nenhuma oportunidade aberta com previsão de fechamento.
        </p>
        <p v-if="fc.no_date_count" class="mt-3 text-xs text-muted">
          {{ fc.no_date_count }} oportunidade(s) sem previsão de fechamento não entram no gráfico.
          Previsões já vencidas contam no mês atual.
        </p>
      </section>

      <section class="card p-5" aria-labelledby="fc-stage">
        <h2 id="fc-stage" class="mb-4 text-[15px]">Por etapa</h2>
        <ul class="space-y-3">
          <li v-for="s in fc.by_stage" :key="s.stage_id">
            <div class="flex items-center gap-2 text-sm">
              <StatusBadge :tone="s.color">{{ s.name }}</StatusBadge>
              <span class="text-xs text-muted">{{ s.count }} · {{ s.probability }}%</span>
              <span class="ml-auto tabular-nums">{{ formatBRL(s.value) }}</span>
            </div>
            <div class="mt-1.5 h-1.5 rounded-full bg-surface-muted" aria-hidden="true">
              <div
                class="h-full rounded-full bg-series-1"
                :style="{ width: `${(Number(s.value) / maxStage) * 100}%` }"
              />
            </div>
            <p class="mt-1 text-right text-[11px] text-muted">
              ponderado {{ formatBRL(s.weighted_value) }}
              <template v-if="Number(s.mrr)"> · {{ formatBRL(s.mrr) }}/mês</template>
            </p>
          </li>
          <li v-if="!fc.by_stage.length" class="py-6 text-center text-sm text-muted">
            Nenhuma oportunidade aberta.
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>
