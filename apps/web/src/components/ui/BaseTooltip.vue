<script setup>
/**
 * Tooltip leve (CSS), exibido no hover e no foco do elemento filho.
 * É só visual: o elemento filho deve ter seu próprio aria-label.
 */
defineProps({
  text: { type: String, required: true },
  /** right | bottom */
  placement: { type: String, default: 'right' },
  disabled: { type: Boolean, default: false },
})

const placements = {
  right: 'left-full top-1/2 ml-2 -translate-y-1/2',
  bottom: 'left-1/2 top-full mt-2 -translate-x-1/2',
}
</script>

<template>
  <div class="group/tt relative flex">
    <slot />
    <span
      v-if="!disabled"
      aria-hidden="true"
      class="pointer-events-none absolute z-50 whitespace-nowrap rounded-md bg-fg px-2 py-1 text-xs font-normal text-white opacity-0 shadow-popover transition-opacity duration-fast group-focus-within/tt:opacity-100 group-hover/tt:opacity-100"
      :class="placements[placement]"
    >
      {{ text }}
    </span>
  </div>
</template>
