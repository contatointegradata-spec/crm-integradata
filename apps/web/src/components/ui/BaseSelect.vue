<script setup>
import { ChevronDown } from 'lucide-vue-next'
import { useId } from 'vue'

defineOptions({ inheritAttrs: false })

const model = defineModel({ type: [String, Number, null], default: '' })

defineProps({
  label: { type: String, default: '' },
  /** [{ value, label }] */
  options: { type: Array, required: true },
  /** Texto da opção vazia; sem ele não há opção vazia */
  placeholder: { type: String, default: '' },
  error: { type: String, default: '' },
  size: { type: String, default: 'md' },
})

const id = useId()
</script>

<template>
  <div class="space-y-1.5" :class="$attrs.class">
    <label v-if="label" :for="id" class="block text-[13px] font-normal text-muted">{{
      label
    }}</label>
    <div class="relative">
      <select
        :id="id"
        v-model="model"
        :aria-invalid="error ? 'true' : undefined"
        class="block w-full appearance-none rounded-md border border-border bg-bg pl-3 pr-8 font-light text-fg transition-[border-color,box-shadow] duration-fast hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10 aria-[invalid=true]:border-danger"
        :class="size === 'sm' ? 'h-8 text-[13px]' : 'h-10 text-sm'"
        v-bind="{ ...$attrs, class: undefined }"
      >
        <option v-if="placeholder" :value="null">{{ placeholder }}</option>
        <option v-for="opt in options" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
      </select>
      <ChevronDown
        class="pointer-events-none absolute right-2.5 top-1/2 size-4 -translate-y-1/2 text-subtle"
        aria-hidden="true"
      />
    </div>
    <p v-if="error" class="text-xs text-danger-fg">{{ error }}</p>
  </div>
</template>
