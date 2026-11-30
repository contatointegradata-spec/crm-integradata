<script setup>
/**
 * Popover simples ancorado no gatilho (slot "trigger"). Fecha com Esc e clique fora.
 * Uso: <PopoverPanel v-model:open="aberto"><template #trigger="{ toggle }">...</template>...</PopoverPanel>
 */
import { onClickOutside } from '@vueuse/core'
import { ref } from 'vue'

const open = defineModel('open', { type: Boolean, default: false })
defineProps({
  align: { type: String, default: 'left' },
  width: { type: String, default: 'w-64' },
})

const root = ref(null)
onClickOutside(root, () => (open.value = false))

function onKeydown(event) {
  if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    event.stopPropagation()
    open.value = false
    root.value?.querySelector('[data-popover-trigger], button')?.focus()
  }
}
</script>

<template>
  <div ref="root" class="relative inline-flex" @keydown="onKeydown">
    <slot name="trigger" :toggle="() => (open = !open)" :open="open" />
    <Transition name="pop">
      <div
        v-if="open"
        class="absolute top-full z-50 mt-1.5 rounded-lg border border-border bg-bg p-1.5 shadow-popover"
        :class="[width, align === 'right' ? 'right-0' : 'left-0']"
      >
        <slot :close="() => (open = false)" />
      </div>
    </Transition>
  </div>
</template>
