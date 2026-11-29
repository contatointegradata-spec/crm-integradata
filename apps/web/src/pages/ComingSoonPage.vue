<script setup>
/** Tela provisória dos módulos ainda "em andamento" (vem de route.meta.navItem). */
import { Check } from 'lucide-vue-next'
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'

const route = useRoute()
const item = computed(() => route.meta.navItem)
</script>

<template>
  <div v-if="item" class="page">
    <header class="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">{{ item.label }}</h1>
        <p class="mt-1.5 max-w-2xl text-sm text-muted">{{ item.description }}</p>
      </div>
      <StatusBadge tone="warning">Em andamento · Fase {{ item.phase }}</StatusBadge>
    </header>

    <section class="card">
      <EmptyState
        :icon="item.icon"
        :title="`${item.label} chega na Fase ${item.phase}`"
        description="A estrutura já está pronta: rota, menu, atalho e lugar no layout. O que vem por aí:"
      >
        <ul class="grid w-full max-w-md gap-2 text-left">
          <li
            v-for="p in item.planned"
            :key="p"
            class="flex items-center gap-2.5 rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg"
          >
            <Check class="size-4 shrink-0 text-brand" aria-hidden="true" /> {{ p }}
          </li>
        </ul>
      </EmptyState>
    </section>
  </div>
</template>
