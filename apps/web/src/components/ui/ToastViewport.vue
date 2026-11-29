<script setup>
import { CircleAlert, CircleCheck, Info, X } from 'lucide-vue-next'

import { useToast } from '@/composables/useToast'

const { toasts, dismiss } = useToast()

const icons = { success: CircleCheck, error: CircleAlert, info: Info }
const iconColors = { success: 'text-success', error: 'text-danger', info: 'text-brand' }

function runAction(toast) {
  toast.action.onClick()
  dismiss(toast.id)
}
</script>

<template>
  <div
    class="pointer-events-none fixed bottom-4 right-4 z-[60] flex w-[calc(100%-2rem)] max-w-sm flex-col gap-2"
    aria-live="polite"
    aria-atomic="false"
  >
    <TransitionGroup name="toast">
      <div
        v-for="t in toasts"
        :key="t.id"
        :role="t.type === 'error' ? 'alert' : 'status'"
        class="pointer-events-auto flex items-start gap-3 rounded-lg border border-border bg-bg px-4 py-3 shadow-popover"
      >
        <component
          :is="icons[t.type]"
          class="mt-px size-4 shrink-0"
          :class="iconColors[t.type]"
          aria-hidden="true"
        />
        <p class="flex-1 text-sm text-fg">{{ t.message }}</p>
        <button
          v-if="t.action"
          type="button"
          class="text-sm font-normal text-brand hover:text-brand-hover"
          @click="runAction(t)"
        >
          {{ t.action.label }}
        </button>
        <button
          type="button"
          class="-mr-1 rounded p-0.5 text-subtle hover:text-fg"
          aria-label="Fechar notificação"
          @click="dismiss(t.id)"
        >
          <X class="size-3.5" aria-hidden="true" />
        </button>
      </div>
    </TransitionGroup>
  </div>
</template>
