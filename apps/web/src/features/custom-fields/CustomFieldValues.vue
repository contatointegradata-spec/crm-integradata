<script setup>
/** Valores dos campos personalizados de um registro, com edição inline. */
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'

import InlineField from '@/components/ui/InlineField.vue'
import { customFieldsApi } from '@/lib/crm'
import { formatDate } from '@/lib/format'

const props = defineProps({
  entity: { type: String, required: true },
  values: { type: Object, default: () => ({}) },
  errors: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['save'])

const { data: fields } = useQuery({
  queryKey: computed(() => ['custom-fields', props.entity]),
  queryFn: () => customFieldsApi.list({ entity: props.entity }),
  staleTime: 5 * 60_000,
})

const inputType = {
  text: 'text',
  number: 'number',
  currency: 'text',
  date: 'date',
  url: 'url',
  select: 'select',
  boolean: 'select',
  multiselect: 'text',
}
const brl = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })

function display(field, value) {
  if (value == null) return null
  if (field.field_type === 'currency') return brl.format(value)
  if (field.field_type === 'date') return formatDate(value)
  if (field.field_type === 'boolean') return value ? 'Sim' : 'Não'
  if (Array.isArray(value)) return value.join(', ')
  return String(value)
}

function editValue(field, value) {
  if (value == null) return null
  if (field.field_type === 'boolean') return value ? 'sim' : 'nao'
  if (Array.isArray(value)) return value.join(', ')
  return String(value)
}

function options(field) {
  if (field.field_type === 'boolean')
    return [
      { value: 'sim', label: 'Sim' },
      { value: 'nao', label: 'Não' },
    ]
  return (field.options ?? []).map((o) => ({ value: o, label: o }))
}
</script>

<template>
  <div v-if="fields?.length">
    <InlineField
      v-for="field in fields"
      :key="field.id"
      :label="field.label + (field.required ? ' *' : '')"
      :type="inputType[field.field_type]"
      :options="options(field)"
      :value="editValue(field, values[field.key])"
      :display="display(field, values[field.key])"
      :placeholder="
        field.field_type === 'multiselect' ? (field.options ?? []).join(', ') : 'Adicionar'
      "
      :error="errors[`cf.${field.key}`]"
      @save="(v) => emit('save', { [field.key]: v })"
    />
  </div>
</template>
