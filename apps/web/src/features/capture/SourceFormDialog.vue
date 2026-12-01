<script setup>
/** Criar/editar uma fonte de captura e suas regras (tags, oportunidade, tarefa). */
import { useMutation, useQuery } from '@tanstack/vue-query'
import { computed, reactive, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import { usePipelines } from '@/composables/usePipelines'
import { useToast } from '@/composables/useToast'
import { captureApi, usersApi } from '@/lib/crm'
import { CONTACT_STATUS, errorMessage, fieldErrors, toOptions } from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  /** null = nova fonte */
  source: { type: Object, default: null },
})
const emit = defineEmits(['close', 'saved'])

const toast = useToast()
const { pipelines } = usePipelines()
const { data: users } = useQuery({ queryKey: ['users'], queryFn: usersApi })

const form = reactive({})
function reset() {
  const s = props.source
  Object.assign(form, {
    name: s?.name ?? '',
    slug: s?.slug ?? '',
    tags: (s?.tag_names ?? []).join(', '),
    contact_status: s?.contact_status ?? 'lead',
    owner_id: s?.owner?.id ?? null,
    create_opportunity: s?.create_opportunity ?? true,
    pipeline_id: s?.pipeline_id ?? null,
    stage_id: s?.stage_id ?? null,
    create_task: s?.create_task ?? true,
    task_due_days: String(s?.task_due_days ?? 0),
    is_active: s?.is_active ?? true,
  })
}
watch(
  () => props.open,
  (open) => open && reset(),
  { immediate: true },
)

// Sugere o identificador a partir do nome (só na criação e enquanto não foi editado à mão).
watch(
  () => form.name,
  (name, old) => {
    if (props.source) return
    const slugify = (v) =>
      (v ?? '')
        .normalize('NFD')
        .replace(/[̀-ͯ]/g, '')
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-|-$/g, '')
    if (!form.slug || form.slug === slugify(old)) form.slug = slugify(name)
  },
)

const pipelineOptions = computed(() => pipelines.value.map((p) => ({ value: p.id, label: p.name })))
const stageOptions = computed(() => {
  const pipeline = pipelines.value.find((p) => p.id === form.pipeline_id) ?? pipelines.value[0]
  return (pipeline?.stages ?? [])
    .filter((s) => s.kind === 'open')
    .map((s) => ({ value: s.id, label: s.name }))
})
const userOptions = computed(() => (users.value ?? []).map((u) => ({ value: u.id, label: u.name })))
watch(
  () => form.pipeline_id,
  () => {
    if (form.stage_id && !stageOptions.value.some((s) => s.value === form.stage_id))
      form.stage_id = null
  },
)

const save = useMutation({
  mutationFn: () => {
    const body = {
      name: form.name,
      tag_names: form.tags
        .split(',')
        .map((t) => t.trim())
        .filter(Boolean),
      contact_status: form.contact_status,
      owner_id: form.owner_id || null,
      create_opportunity: form.create_opportunity,
      pipeline_id: form.create_opportunity ? form.pipeline_id || null : null,
      stage_id: form.create_opportunity ? form.stage_id || null : null,
      create_task: form.create_task,
      task_due_days: Number(form.task_due_days) || 0,
      is_active: form.is_active,
    }
    return props.source
      ? captureApi.updateSource(props.source.id, body)
      : captureApi.createSource({ ...body, slug: form.slug })
  },
  onSuccess: (result) => emit('saved', result),
  onError: (err) => toast.error(errorMessage(err)),
})
const errors = computed(() => fieldErrors(save.error.value))
</script>

<template>
  <BaseDialog
    :open="open"
    :title="source ? `Editar fonte: ${source.name}` : 'Nova fonte de captura'"
    width="max-w-xl"
    @close="emit('close')"
  >
    <form class="space-y-4" @submit.prevent="save.mutate()">
      <div class="grid gap-4 sm:grid-cols-2">
        <BaseInput
          v-model="form.name"
          label="Nome"
          placeholder="Ex.: Site, Prospecção n8n"
          maxlength="100"
          required
          :error="errors.name"
        />
        <BaseInput
          v-model="form.slug"
          label="Identificador na URL"
          placeholder="site"
          maxlength="50"
          :disabled="!!source"
          :hint="source ? 'Não pode ser alterado.' : 'Minúsculas, números e hífen.'"
          :error="errors.slug"
          required
        />
      </div>

      <BaseInput
        v-model="form.tags"
        label="Tags aplicadas"
        placeholder="Ex.: Site, Inbound"
        hint="Separe por vírgula. O tipo de negócio enviado também vira tag."
      />

      <div class="grid gap-4 sm:grid-cols-2">
        <BaseSelect
          v-model="form.contact_status"
          label="Status do contato novo"
          :options="toOptions(CONTACT_STATUS)"
        />
        <BaseSelect
          v-model="form.owner_id"
          label="Responsável"
          placeholder="Primeiro administrador"
          :options="userOptions"
        />
      </div>

      <fieldset class="space-y-3 rounded-lg border border-border p-4">
        <BaseCheckbox v-model="form.create_opportunity" label="Criar oportunidade no pipeline" />
        <div v-if="form.create_opportunity" class="grid gap-4 sm:grid-cols-2">
          <BaseSelect
            v-model="form.pipeline_id"
            label="Pipeline"
            placeholder="Primeiro pipeline"
            :options="pipelineOptions"
          />
          <BaseSelect
            v-model="form.stage_id"
            label="Etapa"
            placeholder="Primeira etapa aberta"
            :options="stageOptions"
          />
        </div>
        <p class="text-xs text-muted">
          Se o contato já tiver uma oportunidade aberta, nenhuma nova é criada.
        </p>
      </fieldset>

      <fieldset class="space-y-3 rounded-lg border border-border p-4">
        <BaseCheckbox v-model="form.create_task" label="Criar tarefa de primeiro contato" />
        <BaseSelect
          v-if="form.create_task"
          v-model="form.task_due_days"
          label="Prazo"
          :options="[
            { value: '0', label: 'Hoje' },
            { value: '1', label: 'Amanhã' },
            { value: '2', label: 'Em 2 dias' },
            { value: '7', label: 'Em 1 semana' },
          ]"
        />
      </fieldset>

      <BaseCheckbox v-model="form.is_active" label="Fonte ativa (aceita envios)" />

      <div class="flex justify-end gap-2 pt-2">
        <BaseButton variant="ghost" type="button" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="save.isPending.value">
          {{ source ? 'Salvar' : 'Criar fonte' }}
        </BaseButton>
      </div>
    </form>
  </BaseDialog>
</template>
