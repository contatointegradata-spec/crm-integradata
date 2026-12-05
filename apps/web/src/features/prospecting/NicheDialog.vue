<script setup>
/**
 * Cria/edita um nicho. O roteiro (dores, oferta, tom, instruções) é lido pela IA do n8n
 * para escrever a 1ª mensagem e pelo agente de atendimento quando o lead responde.
 * Ao criar, o CRM cria sozinho a automação "Prospecção · <tag>".
 */
import { useMutation } from '@tanstack/vue-query'
import { computed, reactive, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import { useToast } from '@/composables/useToast'
import { prospectingApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  niche: { type: Object, default: null },
  tags: { type: Array, default: () => [] },
  usedTagIds: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'saved'])
const toast = useToast()

const state = reactive({})
function reset() {
  const n = props.niche
  Object.assign(state, {
    tag_id: n?.tag_id ?? null,
    name: n?.name ?? '',
    pains: n?.pains ?? '',
    offer: n?.offer ?? '',
    tone: n?.tone ?? '',
    instructions: n?.instructions ?? '',
    is_active: n?.is_active ?? true,
  })
}
watch(
  () => props.open,
  (o) => o && reset(),
  { immediate: true },
)

// Só tags que ainda não têm nicho (uma tag = um nicho).
const tagOptions = computed(() =>
  props.tags
    .filter((t) => t.id === props.niche?.tag_id || !props.usedTagIds.includes(t.id))
    .map((t) => ({ value: t.id, label: t.name })),
)
// Sugere o nome do nicho a partir da tag escolhida.
watch(
  () => state.tag_id,
  (id) => {
    if (!props.niche && id && !state.name) {
      state.name = props.tags.find((t) => t.id === id)?.name ?? ''
    }
  },
)

const save = useMutation({
  mutationFn: () => {
    const body = {
      name: state.name,
      pains: state.pains || null,
      offer: state.offer || null,
      tone: state.tone || null,
      instructions: state.instructions || null,
      is_active: state.is_active,
    }
    return props.niche
      ? prospectingApi.updateNiche(props.niche.id, body)
      : prospectingApi.createNiche({ ...body, tag_id: state.tag_id })
  },
  onSuccess: (saved) => emit('saved', saved),
  onError: (err) => toast.error(errorMessage(err)),
})
</script>

<template>
  <BaseDialog
    :open="open"
    :title="niche ? 'Editar nicho' : 'Novo nicho'"
    width="max-w-2xl"
    @close="emit('close')"
  >
    <form class="space-y-4" @submit.prevent="save.mutate()">
      <div class="grid gap-3 sm:grid-cols-2">
        <BaseSelect
          v-model="state.tag_id"
          label="Tag das empresas"
          :options="tagOptions"
          :disabled="!!niche"
          placeholder="Escolha a tag"
          required
        />
        <BaseInput v-model="state.name" label="Nome do nicho" maxlength="100" required />
      </div>
      <BaseTextarea
        v-model="state.pains"
        label="Dores do nicho"
        :rows="3"
        maxlength="4000"
        placeholder="Ex.: agenda bagunçada no WhatsApp, cliente que falta e não avisa, sem tempo para postar"
      />
      <BaseTextarea
        v-model="state.offer"
        label="O que a Integradata oferece"
        :rows="3"
        maxlength="4000"
        placeholder="Ex.: agendamento automático com lembrete, site com botão de WhatsApp, tráfego local"
      />
      <BaseInput
        v-model="state.tone"
        label="Tom de voz"
        maxlength="200"
        placeholder="Ex.: descontraído e direto, sem termos técnicos"
      />
      <BaseTextarea
        v-model="state.instructions"
        label="Instruções extras para a IA"
        :rows="3"
        maxlength="4000"
        placeholder="Ex.: citar a cidade; perguntar se o dono atende pessoalmente o WhatsApp; nunca falar preço na 1ª mensagem"
      />
      <p class="text-xs text-muted">
        A IA usa este roteiro com os dados da empresa (nome, cidade, segmento, avaliação) para
        escrever uma 1ª mensagem curta e diferente para cada uma.
      </p>
      <div class="flex items-center justify-between gap-2 border-t border-border pt-4">
        <BaseCheckbox v-model="state.is_active" label="Ativo (marcar a tag põe na fila)" />
        <div class="flex gap-2">
          <BaseButton type="button" variant="ghost" @click="emit('close')">Cancelar</BaseButton>
          <BaseButton type="submit" :loading="save.isPending.value">Salvar</BaseButton>
        </div>
      </div>
    </form>
  </BaseDialog>
</template>
