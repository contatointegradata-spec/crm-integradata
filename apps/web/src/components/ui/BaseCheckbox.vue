<script setup>
const model = defineModel({ type: Boolean, default: false })

defineProps({
  label: { type: String, default: '' },
  indeterminate: { type: Boolean, default: false },
})
</script>

<template>
  <label class="inline-flex cursor-pointer select-none items-center gap-2 text-sm text-fg">
    <input
      v-model="model"
      type="checkbox"
      :indeterminate="indeterminate"
      class="size-4 cursor-pointer rounded border-border-strong text-brand accent-[rgb(var(--color-brand))] focus-visible:outline-brand"
      v-bind="$attrs"
    />
    <span v-if="label || $slots.default"
      ><slot>{{ label }}</slot></span
    >
  </label>
</template>
