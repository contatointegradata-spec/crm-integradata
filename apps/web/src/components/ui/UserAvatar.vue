<script setup>
import { computed } from 'vue'

import { initials } from '@/lib/format'

const props = defineProps({
  name: { type: String, default: '' },
  /** sm | md | lg */
  size: { type: String, default: 'md' },
  square: { type: Boolean, default: false },
})

// Cor estável por nome (mesma pessoa, mesma cor), só tons suaves da paleta.
const tones = [
  'bg-brand-soft text-brand-fg',
  'bg-success-soft text-success-fg',
  'bg-warning-soft text-warning-fg',
  'bg-info-soft text-info-fg',
  'bg-danger-soft text-danger-fg',
]
const tone = computed(() => {
  let hash = 0
  for (const ch of props.name) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0
  return tones[hash % tones.length]
})
const sizes = { sm: 'size-6 text-[10px]', md: 'size-8 text-xs', lg: 'size-12 text-base' }
</script>

<template>
  <span
    class="inline-flex shrink-0 select-none items-center justify-center font-normal"
    :class="[tone, sizes[size], square ? 'rounded-lg' : 'rounded-full']"
    aria-hidden="true"
  >
    {{ initials(name) }}
  </span>
</template>
