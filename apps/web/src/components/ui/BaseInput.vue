<script setup>
import { useId } from 'vue'

defineOptions({ inheritAttrs: false })

const model = defineModel({ type: String, default: '' })

defineProps({
  label: { type: String, default: '' },
  type: { type: String, default: 'text' },
  error: { type: String, default: '' },
  hint: { type: String, default: '' },
})

const id = useId()
</script>

<template>
  <div class="space-y-1.5">
    <label v-if="label" :for="id" class="block text-[13px] font-normal text-muted">
      {{ label }}
    </label>
    <input
      :id="id"
      v-model="model"
      :type="type"
      :aria-invalid="error ? 'true' : undefined"
      :aria-describedby="error || hint ? `${id}-msg` : undefined"
      class="block h-10 w-full rounded-md border border-border bg-bg px-3 text-sm font-light text-fg transition-[border-color,box-shadow] duration-fast placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10 aria-[invalid=true]:border-danger"
      v-bind="$attrs"
    />
    <p
      v-if="error || hint"
      :id="`${id}-msg`"
      class="text-xs"
      :class="error ? 'text-danger-fg' : 'text-muted'"
    >
      {{ error || hint }}
    </p>
  </div>
</template>
