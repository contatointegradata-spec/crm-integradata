<script setup>
/** Novo contrato. Vindo de uma oportunidade ganha, já chega com cliente e valores. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EntitySelect from '@/components/ui/EntitySelect.vue'
import MoneyInput from '@/components/ui/MoneyInput.vue'
import { useToast } from '@/composables/useToast'
import { contractsApi, templatesApi } from '@/lib/crm'
import {
  CONTRACT_TYPE,
  PAYMENT_METHOD,
  READJUSTMENT_INDEX,
  errorMessage,
  fieldErrors,
  toDateOnly,
  toOptions,
} from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  /** { opportunity: {id,title,value,mrr,contact,company} , contact, company } */
  defaults: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['close', 'created'])

const router = useRouter()
const toast = useToast()
const qc = useQueryClient()
const errors = ref({})

const { data: templates } = useQuery({
  queryKey: ['contract-templates'],
  queryFn: () => templatesApi.list(),
  enabled: computed(() => props.open),
})
const templateOptions = computed(() =>
  (templates.value ?? []).map((t) => ({ value: t.id, label: t.name })),
)

function addYear(iso) {
  const d = new Date(`${iso}T12:00:00`)
  d.setFullYear(d.getFullYear() + 1)
  d.setDate(d.getDate() - 1)
  return toDateOnly(d)
}

const empty = () => {
  const today = toDateOnly(new Date())
  return {
    title: '',
    template_id: null,
    contract_type: 'fixed_project',
    contact: null,
    company: null,
    value: null,
    monthly_value: null,
    installments_count: 1,
    payment_method: 'pix',
    first_due_date: today,
    start_date: today,
    end_date: addYear(today),
    auto_renew: false,
    readjustment_index: 'none',
  }
}
const form = reactive(empty())
const opportunity = ref(null)

watch(
  () => props.open,
  (open) => {
    if (!open) return
    errors.value = {}
    Object.assign(form, empty())
    const opp = props.defaults.opportunity
    opportunity.value = opp ?? null
    if (opp) {
      Object.assign(form, {
        title: opp.title,
        contact: opp.contact,
        company: opp.company,
        value: opp.value,
        monthly_value: opp.mrr,
        contract_type: opp.mrr ? 'recurring' : 'fixed_project',
        readjustment_index: opp.mrr ? 'ipca' : 'none',
      })
    }
    if (props.defaults.contact) form.contact = props.defaults.contact
    if (props.defaults.company) form.company = props.defaults.company
  },
)
// Primeiro template disponível já vem escolhido
watch(templateOptions, (opts) => {
  if (props.open && !form.template_id && opts.length) form.template_id = opts[0].value
})

const recurring = computed(() => ['recurring', 'maintenance'].includes(form.contract_type))

const save = useMutation({
  mutationFn: () =>
    contractsApi.create({
      title: form.title || null,
      template_id: form.template_id,
      opportunity_id: opportunity.value?.id ?? null,
      contract_type: form.contract_type,
      contact_id: form.contact?.id ?? null,
      company_id: form.company?.id ?? null,
      value: form.value,
      monthly_value: form.monthly_value,
      installments_count: form.value ? Number(form.installments_count) || 1 : null,
      payment_method: form.payment_method,
      first_due_date: form.first_due_date || null,
      start_date: form.start_date || null,
      end_date: form.end_date || null,
      auto_renew: form.auto_renew,
      readjustment_index: form.readjustment_index,
    }),
  onSuccess: (contract) => {
    qc.invalidateQueries({ queryKey: ['contracts'] })
    qc.invalidateQueries({ queryKey: ['opportunities'] })
    toast.success(`Contrato ${contract.number} criado como rascunho`)
    emit('created', contract)
    emit('close')
    router.push(`/contratos/${contract.id}`)
  },
  onError: (err) => {
    errors.value = fieldErrors(err)
    toast.error(errorMessage(err)) // sempre avisa: o erro pode ser de um campo sem destaque na tela
  },
})
</script>

<template>
  <BaseDialog :open="open" title="Novo contrato" width="max-w-2xl" @close="emit('close')">
    <form class="space-y-4" novalidate @submit.prevent="save.mutate()">
      <p v-if="opportunity" class="rounded-md bg-brand-soft/60 px-3 py-2 text-[13px] text-brand-fg">
        A partir da oportunidade “{{ opportunity.title }}”
      </p>
      <div class="grid gap-4 sm:grid-cols-2">
        <BaseInput
          v-model="form.title"
          label="Título (opcional)"
          placeholder="Gerado a partir do tipo e do cliente"
          class="sm:col-span-2"
        />
        <BaseSelect
          v-model="form.template_id"
          label="Template"
          :placeholder="
            templateOptions.length ? 'Sem template (texto em branco)' : 'Nenhum template'
          "
          :options="templateOptions"
        />
        <BaseSelect v-model="form.contract_type" label="Tipo" :options="toOptions(CONTRACT_TYPE)" />
        <EntitySelect v-model="form.contact" label="Contato" kind="contact" />
        <EntitySelect v-model="form.company" label="Empresa" kind="company" />
        <MoneyInput v-model="form.value" label="Valor total / implantação" :error="errors.value" />
        <MoneyInput
          v-model="form.monthly_value"
          label="Valor mensal"
          suffix="/mês"
          :error="errors.monthly_value"
        />
        <BaseInput
          v-if="form.value"
          v-model="form.installments_count"
          type="number"
          min="1"
          max="120"
          label="Parcelas do valor total"
        />
        <BaseSelect
          v-model="form.payment_method"
          label="Forma de pagamento"
          :options="toOptions(PAYMENT_METHOD)"
        />
        <BaseInput v-model="form.first_due_date" type="date" label="1º vencimento" />
        <BaseInput v-model="form.start_date" type="date" label="Início da vigência" />
        <BaseInput
          v-model="form.end_date"
          type="date"
          label="Fim da vigência"
          hint="Vazio = prazo indeterminado"
          :error="errors.end_date"
        />
        <BaseSelect
          v-if="recurring"
          v-model="form.readjustment_index"
          label="Reajuste anual"
          :options="toOptions(READJUSTMENT_INDEX)"
        />
      </div>
      <BaseCheckbox v-if="recurring" v-model="form.auto_renew" class="text-sm">
        Renovar automaticamente ao fim da vigência
      </BaseCheckbox>
      <div class="flex justify-end gap-2 pt-1">
        <BaseButton variant="secondary" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="save.isPending.value">Criar rascunho</BaseButton>
      </div>
    </form>
  </BaseDialog>
</template>
