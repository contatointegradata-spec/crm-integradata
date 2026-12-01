<script setup>
/**
 * Gráfico de colunas agrupadas (1 ou 2 séries), sem biblioteca.
 * - Colunas finas (até 24px), ponta arredondada, nascem de uma linha de base.
 * - Legenda sempre que houver 2 séries; valor e rótulos em cor de texto (não da série).
 * - Passar o mouse/focar numa coluna mostra o valor (tooltip); "Ver tabela" mostra os números.
 * Cores: tokens --color-series-1/2 (paleta validada para daltonismo).
 */
import { computed, ref, useId } from 'vue'

const props = defineProps({
  /** [{ key, label }] — eixo X */
  categories: { type: Array, required: true },
  /** [{ name, values: number[] }] — 1 ou 2 séries */
  series: { type: Array, required: true },
  /** formata valores (tooltip, tabela, eixo) */
  format: { type: Function, default: (v) => String(v) },
  formatAxis: { type: Function, default: null },
  height: { type: Number, default: 180 },
  /** destaca uma categoria (ex.: o mês atual) */
  highlight: { type: String, default: null },
  ariaLabel: { type: String, required: true },
})

const id = useId()
const showTable = ref(false)
const hover = ref(null) // { ci, si }
const colors = ['bg-series-1', 'bg-series-2']

const max = computed(() => {
  const m = Math.max(0, ...props.series.flatMap((s) => s.values.map(Number)))
  if (!m) return 1
  // arredonda o topo da escala para um número "redondo"
  const pow = 10 ** Math.floor(Math.log10(m))
  return Math.ceil(m / pow) * pow
})
const ticks = computed(() => [max.value, max.value / 2, 0])
const axisFmt = (v) => (props.formatAxis ?? props.format)(v)
const pct = (v) => Math.max(0, (Number(v) / max.value) * 100)
</script>

<template>
  <figure class="m-0">
    <div class="mb-3 flex flex-wrap items-center gap-4 text-xs text-muted">
      <template v-if="series.length > 1">
        <span v-for="(s, si) in series" :key="s.name" class="inline-flex items-center gap-1.5">
          <span class="size-2.5 rounded-sm" :class="colors[si]" aria-hidden="true" />
          {{ s.name }}
        </span>
      </template>
      <button
        type="button"
        class="ml-auto text-xs text-muted underline-offset-2 hover:text-fg hover:underline"
        :aria-expanded="showTable"
        :aria-controls="`${id}-table`"
        @click="showTable = !showTable"
      >
        {{ showTable ? 'Ver gráfico' : 'Ver tabela' }}
      </button>
    </div>

    <div v-if="!showTable" class="flex gap-2" role="img" :aria-label="ariaLabel">
      <!-- eixo Y (recessivo) -->
      <div
        class="flex flex-col justify-between text-right text-[10px] tabular-nums text-subtle"
        :style="{ height: `${height}px` }"
        aria-hidden="true"
      >
        <span v-for="t in ticks" :key="t" class="-translate-y-1/2 leading-none last:translate-y-0">
          {{ axisFmt(t) }}
        </span>
      </div>
      <div class="relative min-w-0 flex-1">
        <!-- grade -->
        <div
          class="pointer-events-none absolute inset-x-0 top-0"
          :style="{ height: `${height}px` }"
        >
          <div class="absolute inset-x-0 top-0 border-t border-dashed border-border" />
          <div class="absolute inset-x-0 top-1/2 border-t border-dashed border-border" />
          <div class="absolute inset-x-0 bottom-0 border-t border-border-strong" />
        </div>
        <div class="flex items-end justify-between gap-1" :style="{ height: `${height}px` }">
          <div
            v-for="(cat, ci) in categories"
            :key="cat.key"
            class="relative flex h-full flex-1 items-end justify-center gap-[2px]"
            :class="cat.key === highlight ? 'rounded-t-sm bg-surface-muted/70' : ''"
          >
            <button
              v-for="(s, si) in series"
              :key="s.name"
              type="button"
              class="w-full max-w-[24px] rounded-t-[4px] outline-offset-2 transition-opacity duration-fast"
              :class="[colors[si], hover && hover.ci !== ci ? 'opacity-40' : '']"
              :style="{
                height: `${pct(s.values[ci])}%`,
                minHeight: s.values[ci] > 0 ? '2px' : '0',
              }"
              :aria-label="`${cat.label}, ${s.name}: ${format(s.values[ci])}`"
              @mouseenter="hover = { ci, si }"
              @mouseleave="hover = null"
              @focus="hover = { ci, si }"
              @blur="hover = null"
            />
            <!-- tooltip -->
            <div
              v-if="hover && hover.ci === ci"
              class="pointer-events-none absolute bottom-full z-10 mb-2 whitespace-nowrap rounded-md border border-border bg-bg px-2.5 py-1.5 text-xs shadow-popover"
              role="tooltip"
            >
              <p class="mb-0.5 text-muted">{{ cat.label }}</p>
              <p v-for="(s2, si2) in series" :key="s2.name" class="flex items-center gap-1.5">
                <span class="size-2 rounded-sm" :class="colors[si2]" aria-hidden="true" />
                <span class="text-muted">{{ s2.name }}:</span>
                <span class="tabular-nums text-fg">{{ format(s2.values[ci]) }}</span>
              </p>
            </div>
          </div>
        </div>
        <div class="mt-1.5 flex justify-between gap-1" aria-hidden="true">
          <span
            v-for="cat in categories"
            :key="cat.key"
            class="flex-1 truncate text-center text-[10px]"
            :class="cat.key === highlight ? 'text-fg' : 'text-subtle'"
          >
            {{ cat.label }}
          </span>
        </div>
      </div>
    </div>

    <div
      v-else
      :id="`${id}-table`"
      class="max-h-72 overflow-y-auto rounded-md border border-border"
    >
      <table class="w-full text-sm">
        <caption class="sr-only">
          {{
            ariaLabel
          }}
        </caption>
        <thead class="sticky top-0 bg-surface text-left text-xs text-muted">
          <tr>
            <th scope="col" class="px-3 py-2 font-normal">Período</th>
            <th
              v-for="s in series"
              :key="s.name"
              scope="col"
              class="px-3 py-2 text-right font-normal"
            >
              {{ s.name }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(cat, ci) in categories" :key="cat.key" class="border-t border-border">
            <th scope="row" class="px-3 py-1.5 text-left font-light">{{ cat.label }}</th>
            <td v-for="s in series" :key="s.name" class="px-3 py-1.5 text-right tabular-nums">
              {{ format(s.values[ci]) }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </figure>
</template>
