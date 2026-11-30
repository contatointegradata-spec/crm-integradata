<script setup>
import { useId } from 'vue'

defineOptions({ inheritAttrs: false })

const model = defineModel({ type: [String, null], default: '' })

defineProps({
  label: { type: String, default: '' },
  rows: { type: Number, default: 3 },
  error: { type: String, default: '' },
})

const id = useId()
</script>

<template>
  <div class="space-y-1.5" :class="$attrs.class">
    <label v-if="label" :for="id" class="block text-[13px] font-normal text-muted">{{
      label
    }}</label>
    <textarea
      :id="id"
      v-model="model"
      :rows="rows"
      :aria-invalid="error ? 'true' : undefined"
      class="block w-full resize-y rounded-md border border-border bg-bg px-3 py-2 text-sm font-light text-fg transition-[border-color,box-shadow] duration-fast placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10 aria-[invalid=true]:border-danger"
      v-bind="{ ...$attrs, class: undefined }"
    />
    <p v-if="error" class="text-xs text-danger-fg">{{ error }}</p>
  </div>
</template>
