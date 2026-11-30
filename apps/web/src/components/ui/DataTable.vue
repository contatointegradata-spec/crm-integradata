<script setup>
/**
 * Tabela de registros: seleção em massa, ordenação por coluna, "carregar mais"
 * automático ao chegar no fim (infinite scroll) e skeleton no carregamento.
 * Células customizadas pelo slot `cell-<chave>`.
 */
import { useIntersectionObserver } from '@vueuse/core'
import { ArrowDown, ArrowUp } from 'lucide-vue-next'
import { computed, ref } from 'vue'

import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'

const props = defineProps({
  rows: { type: Array, required: true },
  /** [{ key, label, sortKey?, class? }] */
  columns: { type: Array, required: true },
  loading: { type: Boolean, default: false },
  hasMore: { type: Boolean, default: false },
  loadingMore: { type: Boolean, default: false },
  ariaLabel: { type: String, required: true },
})
const emit = defineEmits(['load-more', 'row-click'])
const selected = defineModel('selected', { type: Array, default: () => [] })
const sort = defineModel('sort', { type: String, default: '' })

const allSelected = computed(
  () => props.rows.length > 0 && props.rows.every((r) => selected.value.includes(r.id)),
)
const someSelected = computed(() => selected.value.length > 0 && !allSelected.value)

function toggleAll() {
  selected.value = allSelected.value ? [] : props.rows.map((r) => r.id)
}

function toggle(id) {
  selected.value = selected.value.includes(id)
    ? selected.value.filter((x) => x !== id)
    : [...selected.value, id]
}

function sortBy(col) {
  if (!col.sortKey) return
  sort.value = sort.value === col.sortKey ? `-${col.sortKey}` : col.sortKey
}

function sortState(col) {
  if (!col.sortKey) return null
  if (sort.value === col.sortKey) return 'ascending'
  if (sort.value === `-${col.sortKey}`) return 'descending'
  return 'none'
}

const sentinel = ref(null)
useIntersectionObserver(sentinel, ([entry]) => {
  if (entry?.isIntersecting && props.hasMore && !props.loadingMore) emit('load-more')
})

function onRowKeydown(event, row) {
  if (event.key === 'Enter' && event.target === event.currentTarget) emit('row-click', row)
}
</script>

<template>
  <div class="card overflow-x-auto">
    <table class="w-full min-w-[760px] border-collapse text-sm" :aria-label="ariaLabel">
      <thead>
        <tr class="border-b border-border text-left text-[12px] text-muted">
          <th scope="col" class="w-10 py-2.5 pl-4">
            <input
              type="checkbox"
              class="size-4 cursor-pointer accent-[rgb(var(--color-brand))]"
              :checked="allSelected"
              :indeterminate="someSelected"
              aria-label="Selecionar todos"
              @change="toggleAll"
            />
          </th>
          <th
            v-for="col in columns"
            :key="col.key"
            scope="col"
            class="whitespace-nowrap px-3 py-2.5 font-normal"
            :class="col.class"
            :aria-sort="sortState(col) ?? undefined"
          >
            <button
              v-if="col.sortKey"
              type="button"
              class="inline-flex items-center gap-1 hover:text-fg"
              @click="sortBy(col)"
            >
              {{ col.label }}
              <ArrowUp v-if="sortState(col) === 'ascending'" class="size-3" aria-hidden="true" />
              <ArrowDown
                v-else-if="sortState(col) === 'descending'"
                class="size-3"
                aria-hidden="true"
              />
            </button>
            <template v-else>{{ col.label }}</template>
          </th>
        </tr>
      </thead>
      <tbody>
        <template v-if="loading">
          <tr v-for="i in 6" :key="i" class="border-b border-border last:border-0">
            <td class="py-3 pl-4"><SkeletonBlock class="size-4" /></td>
            <td v-for="col in columns" :key="col.key" class="px-3 py-3">
              <SkeletonBlock class="h-4 w-3/4" />
            </td>
          </tr>
        </template>
        <tr
          v-for="row in rows"
          v-else
          :key="row.id"
          tabindex="0"
          class="cursor-pointer border-b border-border transition-colors duration-fast last:border-0 hover:bg-surface focus-visible:bg-surface focus-visible:outline-none"
          :class="selected.includes(row.id) ? 'bg-brand-soft/40' : ''"
          @click="emit('row-click', row)"
          @keydown="onRowKeydown($event, row)"
        >
          <td class="py-2.5 pl-4" @click.stop>
            <input
              type="checkbox"
              class="size-4 cursor-pointer accent-[rgb(var(--color-brand))]"
              :checked="selected.includes(row.id)"
              :aria-label="`Selecionar ${row.name}`"
              @change="toggle(row.id)"
            />
          </td>
          <td v-for="col in columns" :key="col.key" class="px-3 py-2.5" :class="col.class">
            <slot :name="`cell-${col.key}`" :row="row">{{ row[col.key] ?? '' }}</slot>
          </td>
        </tr>
      </tbody>
    </table>
    <div v-if="!loading && !rows.length" class="border-t border-border">
      <slot name="empty" />
    </div>
    <div ref="sentinel" class="h-px" />
    <div v-if="loadingMore" class="p-3 text-center text-xs text-muted">Carregando…</div>
  </div>
</template>
