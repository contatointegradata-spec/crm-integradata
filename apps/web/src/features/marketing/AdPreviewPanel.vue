<script setup>
/**
 * Abas de posicionamento (Feed do Facebook, Feed do Instagram, Stories, Reels) com a prévia
 * desenhada pelo CRM. `ad` são as props do AdPreview (texto, mídia, botão...).
 */
import { computed, ref, watch } from 'vue'

import AdPreview from '@/features/marketing/AdPreview.vue'

const props = defineProps({
  /** [{ key, label }] na ordem das abas. */
  placements: { type: Array, required: true },
  ad: { type: Object, required: true },
})

const current = ref(props.placements[0]?.key ?? 'facebook_feed')
// Se o posicionamento escolhido sumir (ex.: desligou o Instagram), volta para o primeiro.
watch(
  () => props.placements.map((p) => p.key).join(),
  () => {
    if (!props.placements.some((p) => p.key === current.value)) {
      current.value = props.placements[0]?.key ?? 'facebook_feed'
    }
  },
)
const active = computed(() => current.value)
</script>

<template>
  <div class="space-y-3">
    <div
      v-if="placements.length > 1"
      role="tablist"
      aria-label="Posicionamento da prévia"
      class="flex flex-wrap gap-1"
    >
      <button
        v-for="p in placements"
        :key="p.key"
        type="button"
        role="tab"
        :aria-selected="active === p.key"
        class="rounded-full px-2.5 py-1 text-xs transition-colors duration-150"
        :class="active === p.key ? 'bg-fg text-bg' : 'bg-surface text-muted hover:text-fg'"
        @click="current = p.key"
      >
        {{ p.label }}
      </button>
    </div>
    <p v-else-if="placements.length" class="text-xs text-muted">{{ placements[0].label }}</p>
    <AdPreview :key="active" :placement="active" v-bind="ad" />
  </div>
</template>
