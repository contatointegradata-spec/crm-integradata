<script setup>
import { X } from 'lucide-vue-next'

import StatusBadge from '@/components/ui/StatusBadge.vue'

defineProps({
  tag: { type: Object, required: true },
  removable: { type: Boolean, default: false },
})
const emit = defineEmits(['remove'])
</script>

<template>
  <StatusBadge :tone="tag.color">
    {{ tag.name }}
    <button
      v-if="removable"
      type="button"
      class="-mr-1 rounded-full p-0.5 hover:bg-fg/10"
      :aria-label="`Remover tag ${tag.name}`"
      @click.stop="emit('remove', tag)"
    >
      <X class="size-3" aria-hidden="true" />
    </button>
  </StatusBadge>
</template>
