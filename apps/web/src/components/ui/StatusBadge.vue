<script setup>
defineProps({
  /** neutral | brand | success | warning | danger | info */
  tone: { type: String, default: 'neutral' },
})

const tones = {
  neutral: 'bg-surface-muted text-muted',
  brand: 'bg-brand-soft text-brand-fg',
  success: 'bg-success-soft text-success-fg',
  warning: 'bg-warning-soft text-warning-fg',
  danger: 'bg-danger-soft text-danger-fg',
  info: 'bg-info-soft text-info-fg',
}
</script>

<template>
  <span
    class="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-normal leading-4"
    :class="tones[tone]"
  >
    <slot />
  </span>
</template>
