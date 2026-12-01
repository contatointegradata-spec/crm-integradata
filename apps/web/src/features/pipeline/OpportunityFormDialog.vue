<script setup>
import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { computed, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EntitySelect from '@/components/ui/EntitySelect.vue'
import MoneyInput from '@/components/ui/MoneyInput.vue'
import { usePipelines } from '@/composables/usePipelines'
import { useToast } from '@/composables/useToast'
import { opportunitiesApi } from '@/lib/crm'
import { errorMessage, fieldErrors } from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  /** { contact, company, stage_id, pipeline_id } */
  defaults: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['close', 'created'])

const router = useRouter()
const toast = useToast()
const qc = useQueryClient()
const { pipelines, current } = usePipelines()

const empty = () => ({
  title: '',
  pipeline_id: current.value?.id ?? null,
  stage_id: null,
  contact: null,
  company: null,
  value: null,
  mrr: null,
  expected_close_date: '',
  source: '',
  products: '',
})
const form = reactive(empty())
const errors = ref({})

watch(
  () => props.open,
  (open) => {
    if (!open) return
    Object.assign(form, empty(), props.defaults)
    errors.value = {}
  },
)

const pipeline = computed(() => pipelines.value.find((p) => p.id === form.pipeline_id))
const pipelineOptions = computed(() => pipelines.value.map((p) => ({ value: p.id, label: p.name })))
const stageOptions = computed(() =>
  (pipeline.value?.stages ?? [])
    .filter((s) => s.kind === 'open')
    .map((s) => ({ value: s.id, label: `${s.name} (${s.probability}%)` })),
)
watch(
  () => form.pipeline_id,
  () => {
    if (!stageOptions.value.some((o) => o.value === form.stage_id)) {
      form.stage_id = stageOptions.value[0]?.value ?? null
    }
  },
  { immediate: true },
)

const save = useMutation({
  mutationFn: () =>
    opportunitiesApi.create({
      title: form.title,
      pipeline_id: form.pipeline_id,
      stage_id: form.stage_id,
      contact_id: form.contact?.id ?? null,
      company_id: form.company?.id ?? null,
      value: form.value,
      mrr: form.mrr,
      expected_close_date: form.expected_close_date || null,
      source: form.source,
      products: form.products
        .split(',')
        .map((p) => p.trim())
        .filter(Boolean),
    }),
  onSuccess: (opp) => {
    qc.invalidateQueries({ queryKey: ['opportunities'] })
    qc.invalidateQueries({ queryKey: ['dashboard'] })
    toast.success('Oportunidade criada', {
      action: { label: 'Abrir', onClick: () => router.push(`/pipeline/${opp.id}`) },
    })
    emit('created', opp)
    emit('close')
  },
  onError: (err) => {
    errors.value = fieldErrors(err)
    toast.error(errorMessage(err)) // sempre avisa: o erro pode ser de um campo sem destaque na tela
  },
})
</script>

<template>
  <BaseDialog :open="open" title="Nova oportunidade" width="max-w-xl" @close="emit('close')">
    <form class="space-y-4" novalidate @submit.prevent="save.mutate()">
      <BaseInput
        v-model="form.title"
        label="Título"
        required
        autocomplete="off"
        placeholder="Ex.: Site + tráfego pago para a Clínica Bella"
        :error="errors.title"
      />
      <div class="grid gap-4 sm:grid-cols-2">
        <BaseSelect
          v-if="pipelines.length > 1"
          v-model="form.pipeline_id"
          label="Pipeline"
          :options="pipelineOptions"
        />
        <BaseSelect v-model="form.stage_id" label="Etapa" :options="stageOptions" />
        <EntitySelect v-model="form.contact" label="Contato" kind="contact" />
        <EntitySelect v-model="form.company" label="Empresa" kind="company" />
        <MoneyInput v-model="form.value" label="Valor único (projeto)" :error="errors.value" />
        <MoneyInput v-model="form.mrr" label="Recorrente" suffix="/mês" :error="errors.mrr" />
        <BaseInput v-model="form.expected_close_date" type="date" label="Previsão de fechamento" />
        <BaseInput v-model="form.source" label="Origem" placeholder="Indicação, Instagram…" />
      </div>
      <BaseInput
        v-model="form.products"
        label="Produtos/serviços"
        placeholder="Site, Tráfego pago, Automação (separe por vírgula)"
      />
      <div class="flex justify-end gap-2 pt-1">
        <BaseButton variant="secondary" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="save.isPending.value">Criar oportunidade</BaseButton>
      </div>
    </form>
  </BaseDialog>
</template>
