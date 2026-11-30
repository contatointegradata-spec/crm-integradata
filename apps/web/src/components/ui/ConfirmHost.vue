<script setup>
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import { useConfirmState } from '@/composables/useConfirm'

const { state, answer } = useConfirmState()
</script>

<template>
  <BaseDialog
    :open="state.open"
    :title="state.options.title ?? 'Confirmar'"
    width="max-w-md"
    @close="answer(false)"
  >
    <p v-if="state.options.message" class="text-sm text-muted">{{ state.options.message }}</p>
    <div class="mt-5 flex justify-end gap-2">
      <BaseButton variant="secondary" @click="answer(false)">
        {{ state.options.cancelLabel }}
      </BaseButton>
      <BaseButton :variant="state.options.danger ? 'danger' : 'primary'" @click="answer(true)">
        {{ state.options.confirmLabel }}
      </BaseButton>
    </div>
  </BaseDialog>
</template>
