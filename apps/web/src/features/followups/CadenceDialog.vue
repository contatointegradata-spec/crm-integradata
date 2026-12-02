<script setup>
/**
 * Criar/editar uma cadência. Cada passo tem "esperar X horas" e o objetivo da mensagem:
 * o agente de IA do n8n escreve o texto a partir do objetivo e da conversa recente.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Plus, Trash2 } from 'lucide-vue-next'
import { computed, reactive, ref, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import { useToast } from '@/composables/useToast'
import { followupsApi, pipelinesApi } from '@/lib/crm'
import { errorMessage, toOptions } from '@/lib/format'

import { TRIGGERS, WEEKDAYS } from './constants'

const props = defineProps({
  open: { type: Boolean, default: false },
  cadence: { type: Object, default: null }, // null = nova
})
const emit = defineEmits(['close'])

const toast = useToast()
const qc = useQueryClient()
const pipelines = useQuery({
  queryKey: ['pipelines', 'list', {}],
  queryFn: () => pipelinesApi.list(),
  enabled: () => props.open,
})
const stageOptions = computed(() =>
  (pipelines.data.value ?? []).flatMap((p) =>
    p.stages.map((s) => ({ value: s.id, label: `${p.name} › ${s.name}` })),
  ),
)

const blank = () => ({
  name: '',
  trigger: 'lead.qualified',
  trigger_stage_id: null,
  remarketing_days: '',
  steps: [{ delay_hours: 2, objective: '' }],
  business_hours: true,
  // Strings porque o BaseInput trabalha com texto; viram número ao salvar.
  start_hour: '8',
  end_hour: '18',
  weekdays: [0, 1, 2, 3, 4],
  is_active: true,
})
const form = reactive(blank())
const error = ref('')

watch(
  () => props.open,
  (open) => {
    if (!open) return
    error.value = ''
    const src = props.cadence ? JSON.parse(JSON.stringify(props.cadence)) : blank()
    Object.assign(form, blank(), src, {
      start_hour: String(src.start_hour),
      end_hour: String(src.end_hour),
      remarketing_days: src.remarketing_days ? String(src.remarketing_days) : '',
    })
  },
)

const isRemarketing = computed(() => form.trigger.startsWith('remarketing'))

function toggleDay(d) {
  form.weekdays = form.weekdays.includes(d)
    ? form.weekdays.filter((x) => x !== d)
    : [...form.weekdays, d].sort()
}

const save = useMutation({
  mutationFn: () => {
    const body = {
      ...form,
      start_hour: Number(form.start_hour),
      end_hour: Number(form.end_hour),
      remarketing_days: isRemarketing.value ? Number(form.remarketing_days) || null : null,
      trigger_stage_id: form.trigger === 'stage_entered' ? form.trigger_stage_id : null,
      steps: form.steps.map((s) => ({ ...s, delay_hours: Number(s.delay_hours) || 0 })),
    }
    delete body.id
    delete body.active_runs
    return props.cadence
      ? followupsApi.updateCadence(props.cadence.id, body)
      : followupsApi.createCadence(body)
  },
  onSuccess: () => {
    qc.invalidateQueries({ queryKey: ['followups'] })
    toast.success('Cadência salva.')
    emit('close')
  },
  onError: (err) => (error.value = errorMessage(err)),
})
</script>

<template>
  <BaseDialog
    :open="open"
    :title="cadence ? 'Editar cadência' : 'Nova cadência'"
    width="max-w-2xl"
    @close="emit('close')"
  >
    <form class="max-h-[70vh] space-y-4 overflow-y-auto pr-1" @submit.prevent="save.mutate()">
      <BaseInput v-model="form.name" label="Nome" maxlength="100" required />
      <div class="grid gap-3 sm:grid-cols-2">
        <BaseSelect v-model="form.trigger" label="Quando começa" :options="toOptions(TRIGGERS)" />
        <BaseSelect
          v-if="form.trigger === 'stage_entered'"
          v-model="form.trigger_stage_id"
          label="Etapa"
          placeholder="Escolha a etapa"
          :options="stageOptions"
        />
        <BaseInput
          v-if="isRemarketing"
          v-model="form.remarketing_days"
          type="number"
          min="1"
          max="365"
          label="Depois de quantos dias"
        />
      </div>

      <fieldset class="space-y-2">
        <legend class="mb-1 text-[13px] text-muted">
          Passos (a IA escreve cada mensagem a partir do objetivo e da conversa)
        </legend>
        <div
          v-for="(step, i) in form.steps"
          :key="i"
          class="flex items-start gap-2 rounded-lg border border-border p-3"
        >
          <span class="mt-2 w-5 shrink-0 text-[13px] text-subtle">{{ i + 1 }}.</span>
          <label class="w-28 shrink-0">
            <span class="mb-1 block text-[12px] text-muted">
              {{ i === 0 ? 'Esperar (h)' : 'Depois de (h)' }}
            </span>
            <input
              v-model="step.delay_hours"
              type="number"
              min="0"
              step="1"
              class="h-9 w-full rounded-md border border-border px-2 text-sm font-light focus:border-brand focus:outline-none"
            />
          </label>
          <label class="min-w-0 flex-1">
            <span class="mb-1 block text-[12px] text-muted">Objetivo da mensagem</span>
            <textarea
              v-model="step.objective"
              rows="2"
              maxlength="1000"
              required
              placeholder="Ex.: retomar o interesse e oferecer uma reunião de 20 minutos"
              class="w-full rounded-md border border-border px-2.5 py-1.5 text-sm font-light focus:border-brand focus:outline-none"
            />
          </label>
          <BaseButton
            variant="ghost"
            size="icon"
            class="mt-5"
            :disabled="form.steps.length === 1"
            :aria-label="`Remover passo ${i + 1}`"
            @click="form.steps.splice(i, 1)"
          >
            <Trash2 class="size-4" aria-hidden="true" />
          </BaseButton>
        </div>
        <BaseButton
          variant="secondary"
          size="sm"
          :disabled="form.steps.length >= 10"
          @click="form.steps.push({ delay_hours: 48, objective: '' })"
        >
          <Plus class="size-4" aria-hidden="true" /> Adicionar passo
        </BaseButton>
      </fieldset>

      <fieldset class="space-y-2 rounded-lg border border-border p-3">
        <BaseCheckbox v-model="form.business_hours" label="Só em horário comercial" />
        <div v-if="form.business_hours" class="flex flex-wrap items-end gap-3">
          <BaseInput
            v-model="form.start_hour"
            type="number"
            min="0"
            max="23"
            label="Das (h)"
            class="w-24"
          />
          <BaseInput
            v-model="form.end_hour"
            type="number"
            min="1"
            max="24"
            label="Até (h)"
            class="w-24"
          />
          <div role="group" aria-label="Dias da semana" class="flex gap-1">
            <button
              v-for="(d, idx) in WEEKDAYS"
              :key="d"
              type="button"
              class="h-9 w-10 rounded-md border text-[13px] transition-colors duration-fast"
              :class="
                form.weekdays.includes(idx)
                  ? 'border-brand bg-brand-soft text-brand-fg'
                  : 'border-border text-muted hover:border-border-strong'
              "
              :aria-pressed="form.weekdays.includes(idx)"
              @click="toggleDay(idx)"
            >
              {{ d }}
            </button>
          </div>
        </div>
      </fieldset>

      <BaseCheckbox v-model="form.is_active" label="Ativa" />
      <p v-if="error" role="alert" class="text-sm text-danger">{{ error }}</p>
      <div class="flex justify-end gap-2 border-t border-border pt-4">
        <BaseButton variant="secondary" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="save.isPending.value">Salvar</BaseButton>
      </div>
    </form>
  </BaseDialog>
</template>
