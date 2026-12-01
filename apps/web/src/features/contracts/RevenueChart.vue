<script setup>
/** Receita prevista (parcelas a vencer) x realizada (pagamentos), 5 meses atrás a 6 à frente. */
import { computed } from 'vue'

import ColumnChart from '@/components/ui/ColumnChart.vue'
import { formatBRL, monthLabel } from '@/lib/format'

const props = defineProps({ months: { type: Array, required: true } })

const current = new Date().toISOString().slice(0, 7)
const categories = computed(() =>
  props.months.map((m) => ({ key: m.month, label: monthLabel(m.month) })),
)
const series = computed(() => [
  { name: 'Prevista', values: props.months.map((m) => Number(m.expected)) },
  { name: 'Recebida', values: props.months.map((m) => Number(m.received)) },
])
</script>

<template>
  <ColumnChart
    :categories="categories"
    :series="series"
    :highlight="current"
    :format="(v) => formatBRL(v)"
    :format-axis="(v) => formatBRL(v, { compact: true })"
    aria-label="Receita prevista e recebida por mês"
  />
</template>
