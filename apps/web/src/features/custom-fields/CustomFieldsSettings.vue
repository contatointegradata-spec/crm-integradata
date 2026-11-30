<script setup>
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Trash2 } from 'lucide-vue-next'
import { computed, reactive, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { customFieldsApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const ENTITIES = [
  { value: 'contact', label: 'Contatos' },
  { value: 'company', label: 'Empresas' },
  { value: 'opportunity', label: 'Oportunidades (Fase 2)' },
  { value: 'contract', label: 'Contratos (Fase 2)' },
]
const TYPES = [
  { value: 'text', label: 'Texto' },
  { value: 'number', label: 'Número' },
  { value: 'currency', label: 'Moeda (R$)' },
  { value: 'date', label: 'Data' },
  { value: 'select', label: 'Lista (uma opção)' },
  { value: 'multiselect', label: 'Lista (várias opções)' },
  { value: 'boolean', label: 'Sim/Não' },
  { value: 'url', label: 'Link (URL)' },
]
const typeLabel = (t) => TYPES.find((x) => x.value === t)?.label ?? t

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const entity = ref('contact')

const { data: fields } = useQuery({
  queryKey: computed(() => ['custom-fields', entity.value]),
  queryFn: () => customFieldsApi.list({ entity: entity.value }),
})

const form = reactive({ label: '', field_type: 'text', options: '', required: false })
const needsOptions = computed(() => ['select', 'multiselect'].includes(form.field_type))
const invalidate = () => qc.invalidateQueries({ queryKey: ['custom-fields'] })

const create = useMutation({
  mutationFn: () =>
    customFieldsApi.create({
      entity: entity.value,
      label: form.label,
      field_type: form.field_type,
      required: form.required,
      options: needsOptions.value
        ? form.options
            .split(/[\n,]/)
            .map((o) => o.trim())
            .filter(Boolean)
        : null,
      position: fields.value?.length ?? 0,
    }),
  onSuccess: () => {
    Object.assign(form, { label: '', field_type: 'text', options: '', required: false })
    invalidate()
    toast.success('Campo criado')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
const update = useMutation({
  mutationFn: ({ id, ...body }) => customFieldsApi.update(id, body),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})
const remove = useMutation({
  mutationFn: (id) => customFieldsApi.remove(id),
  onSuccess: invalidate,
})

async function askRemove(field) {
  const ok = await confirm({
    title: `Excluir o campo “${field.label}”?`,
    message: 'Os valores já preenchidos deixam de aparecer nas fichas.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(field.id)
}
</script>

<template>
  <div>
    <div class="mb-5 flex flex-wrap gap-1" role="tablist" aria-label="Tipo de registro">
      <button
        v-for="e in ENTITIES"
        :key="e.value"
        type="button"
        role="tab"
        :aria-selected="entity === e.value"
        class="h-8 rounded-full border px-3 text-[13px] transition-colors duration-fast"
        :class="
          entity === e.value
            ? 'border-brand bg-brand-soft text-brand-fg'
            : 'border-border text-muted hover:text-fg'
        "
        @click="entity = e.value"
      >
        {{ e.label }}
      </button>
    </div>

    <ul class="mb-6 divide-y divide-border rounded-lg border border-border">
      <li
        v-for="field in fields"
        :key="field.id"
        class="flex flex-wrap items-center gap-3 px-4 py-3"
      >
        <div class="min-w-0 flex-1">
          <p class="text-sm">{{ field.label }}</p>
          <p class="text-xs text-muted">
            {{ typeLabel(field.field_type) }} · chave <code>{{ field.key }}</code>
            <template v-if="field.options?.length"> · {{ field.options.join(', ') }}</template>
          </p>
        </div>
        <BaseCheckbox
          :model-value="field.required"
          class="text-[13px] text-muted"
          @update:model-value="(v) => update.mutate({ id: field.id, required: v })"
        >
          Obrigatório
        </BaseCheckbox>
        <button
          type="button"
          class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-danger"
          :aria-label="`Excluir campo ${field.label}`"
          @click="askRemove(field)"
        >
          <Trash2 class="size-4" aria-hidden="true" />
        </button>
      </li>
      <li v-if="!fields?.length" class="px-4 py-8 text-center text-sm text-muted">
        Nenhum campo personalizado para este tipo de registro.
      </li>
    </ul>

    <form class="space-y-4 rounded-lg border border-border p-4" @submit.prevent="create.mutate()">
      <h3 class="text-sm">Novo campo</h3>
      <div class="grid gap-4 sm:grid-cols-2">
        <BaseInput
          v-model="form.label"
          label="Nome do campo"
          placeholder="Ex.: Faturamento mensal"
        />
        <BaseSelect v-model="form.field_type" label="Tipo" :options="TYPES" />
      </div>
      <BaseInput
        v-if="needsOptions"
        v-model="form.options"
        label="Opções (separadas por vírgula)"
        placeholder="Site, Tráfego pago, Automação"
      />
      <div class="flex items-center justify-between">
        <BaseCheckbox v-model="form.required" class="text-[13px] text-muted"
          >Obrigatório</BaseCheckbox
        >
        <BaseButton type="submit" :disabled="!form.label.trim()" :loading="create.isPending.value">
          Criar campo
        </BaseButton>
      </div>
      <StatusBadge v-if="entity === 'opportunity' || entity === 'contract'" tone="info">
        Os campos já ficam definidos e aparecem quando o módulo chegar (Fase 2).
      </StatusBadge>
    </form>
  </div>
</template>
