<script setup>
defineProps({
  icon: { type: [Object, Function], default: null },
  title: { type: String, required: true },
  description: { type: String, default: '' },
})
</script>

<template>
  <div class="flex flex-col items-center px-6 py-14 text-center">
    <div
      v-if="icon"
      class="mb-5 flex size-12 items-center justify-center rounded-xl bg-brand-soft text-brand"
      aria-hidden="true"
    >
      <component :is="icon" class="size-[22px]" :stroke-width="1.6" />
    </div>
    <h2 class="text-base font-normal text-fg">{{ title }}</h2>
    <p v-if="description" class="mt-1.5 max-w-sm text-sm text-muted">{{ description }}</p>
    <div v-if="$slots.default" class="mt-6 flex flex-wrap items-center justify-center gap-2">
      <slot />
    </div>
  </div>
</template>
