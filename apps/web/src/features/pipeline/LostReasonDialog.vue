<script setup>
/** Pede o motivo da perda (obrigatório). Sugere os motivos mais comuns. */
import { nextTick, ref, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'

const props = defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: '' },
})
const emit = defineEmits(['close', 'confirm'])

const SUGGESTIONS = [
  'Preço',
  'Escolheu concorrente',
  'Sem orçamento agora',
  'Sem resposta',
  'Fez internamente',
  'Fora do perfil',
]
const reason = ref('')
const input = ref(null)

watch(
  () => props.open,
  async (open) => {
    if (open) {
      reason.value = ''
      await nextTick()
      input.value?.focus()
    }
  },
)

function confirm() {
  if (reason.value.trim()) emit('confirm', reason.value.trim())
}
</script>

<template>
  <BaseDialog :open="open" title="Por que foi perdida?" width="max-w-md" @close="emit('close')">
    <p v-if="title" class="mb-3 text-sm text-muted">{{ title }}</p>
    <form @submit.prevent="confirm">
      <input
        ref="input"
        v-model="reason"
        type="text"
        maxlength="300"
        aria-label="Motivo da perda"
        placeholder="Motivo"
        class="h-10 w-full rounded-md border border-border px-3 text-sm font-light focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
      />
      <div class="mt-3 flex flex-wrap gap-1.5">
        <button
          v-for="s in SUGGESTIONS"
          :key="s"
          type="button"
          class="h-7 rounded-full border border-border px-2.5 text-xs text-muted hover:border-brand hover:text-brand"
          @click="reason = s"
        >
          {{ s }}
        </button>
      </div>
      <div class="mt-5 flex justify-end gap-2">
        <BaseButton variant="secondary" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" variant="danger" :disabled="!reason.trim()">
          Marcar como perdida
        </BaseButton>
      </div>
    </form>
  </BaseDialog>
</template>
