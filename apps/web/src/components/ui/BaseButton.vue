<script setup>
import { LoaderCircle } from 'lucide-vue-next'

defineProps({
  /** primary | secondary | ghost | danger */
  variant: { type: String, default: 'primary' },
  /** sm | md | lg | icon */
  size: { type: String, default: 'md' },
  type: { type: String, default: 'button' },
  loading: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})

const variants = {
  primary: 'bg-brand text-white hover:bg-brand-hover',
  secondary: 'border border-border bg-bg text-fg hover:border-border-strong hover:bg-surface',
  ghost: 'text-muted hover:bg-surface-muted hover:text-fg',
  danger: 'bg-danger text-white hover:bg-danger-fg',
}

const sizes = {
  sm: 'h-8 gap-1.5 px-3 text-[13px]',
  md: 'h-9 gap-2 px-4 text-sm',
  lg: 'h-11 gap-2 px-5 text-[15px]',
  icon: 'size-9 justify-center',
}
</script>

<template>
  <button
    :type="type"
    :disabled="disabled || loading"
    :aria-busy="loading || undefined"
    class="inline-flex select-none items-center justify-center whitespace-nowrap rounded-md font-normal transition-colors duration-fast disabled:pointer-events-none disabled:opacity-50"
    :class="[variants[variant], sizes[size]]"
  >
    <LoaderCircle v-if="loading" class="size-4 animate-spin" aria-hidden="true" />
    <slot />
  </button>
</template>
