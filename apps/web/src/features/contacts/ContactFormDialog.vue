<script setup>
import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EntitySelect from '@/components/ui/EntitySelect.vue'
import { useToast } from '@/composables/useToast'
import TagPicker from '@/features/tags/TagPicker.vue'
import TagList from '@/features/tags/TagList.vue'
import { contactsApi } from '@/lib/crm'
import { CONTACT_STATUS, errorMessage, fieldErrors } from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  /** valores iniciais, ex.: { company: { id, name } } */
  defaults: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['close', 'created'])

const router = useRouter()
const toast = useToast()
const qc = useQueryClient()

const empty = () => ({
  name: '',
  email: '',
  phone: '',
  whatsapp: true,
  job_title: '',
  company: null,
  status: 'lead',
  source: '',
  tag_ids: [],
})
const form = reactive(empty())
const errors = ref({})
const duplicate = ref(null)

watch(
  () => props.open,
  (open) => {
    if (open) {
      Object.assign(form, empty(), props.defaults)
      errors.value = {}
      duplicate.value = null
    }
  },
)

const statusOptions = Object.entries(CONTACT_STATUS).map(([value, s]) => ({
  value,
  label: s.label,
}))

function payload() {
  return {
    name: form.name,
    job_title: form.job_title,
    status: form.status,
    source: form.source,
    company_id: form.company?.id ?? null,
    company_name: form.company && !form.company.id ? form.company.name : null,
    emails: form.email ? [{ email: form.email }] : [],
    phones: form.phone ? [{ phone: form.phone, is_whatsapp: form.whatsapp }] : [],
    tag_ids: form.tag_ids,
  }
}

const save = useMutation({
  mutationFn: (allowDuplicate) =>
    contactsApi.create(payload(), allowDuplicate ? { allow_duplicate: true } : undefined),
  onSuccess: (contact) => {
    qc.invalidateQueries({ queryKey: ['contacts'] })
    qc.invalidateQueries({ queryKey: ['companies'] })
    qc.invalidateQueries({ queryKey: ['today'] })
    toast.success('Contato criado', {
      action: { label: 'Abrir', onClick: () => router.push(`/contatos/${contact.id}`) },
    })
    emit('created', contact)
    emit('close')
  },
  onError: (err) => {
    errors.value = fieldErrors(err)
    if (err.code === 'duplicate_contact') duplicate.value = err.details?.matches?.[0]
    else toast.error(errorMessage(err)) // sempre avisa: o erro pode ser de um campo sem destaque na tela
  },
})

function openDuplicate() {
  emit('close')
  router.push(`/contatos/${duplicate.value.id}`)
}
</script>

<template>
  <BaseDialog :open="open" title="Novo contato" width="max-w-xl" @close="emit('close')">
    <form class="space-y-4" novalidate @submit.prevent="save.mutate(false)">
      <BaseInput
        v-model="form.name"
        label="Nome"
        required
        autocomplete="off"
        :error="errors.name"
        placeholder="Nome completo"
      />
      <div class="grid gap-4 sm:grid-cols-2">
        <BaseInput
          v-model="form.email"
          label="E-mail"
          type="email"
          :error="errors['emails.0.email']"
        />
        <div class="space-y-1.5">
          <BaseInput
            v-model="form.phone"
            label="Telefone"
            type="tel"
            placeholder="(34) 99999-0000"
            :error="errors['phones.0.phone']"
          />
          <BaseCheckbox v-model="form.whatsapp" class="text-[13px] text-muted">
            É WhatsApp
          </BaseCheckbox>
        </div>
        <BaseInput v-model="form.job_title" label="Cargo" />
        <EntitySelect
          v-model="form.company"
          label="Empresa"
          kind="company"
          allow-create
          placeholder="Buscar ou criar empresa…"
        />
        <BaseSelect v-model="form.status" label="Status" :options="statusOptions" />
        <BaseInput v-model="form.source" label="Origem" placeholder="Indicação, Instagram, site…" />
      </div>
      <div class="flex flex-wrap items-center gap-1.5">
        <TagList v-model="form.tag_ids" removable />
        <TagPicker v-model="form.tag_ids" />
      </div>

      <div
        v-if="duplicate"
        role="alert"
        class="rounded-md border border-warning/30 bg-warning-soft px-3 py-2.5 text-[13px] text-warning-fg"
      >
        Já existe um contato com este e-mail ou telefone:
        <button type="button" class="font-normal underline" @click="openDuplicate">
          {{ duplicate.name }}
        </button>
        <div class="mt-2">
          <BaseButton size="sm" variant="secondary" @click="save.mutate(true)">
            Criar mesmo assim
          </BaseButton>
        </div>
      </div>

      <div class="flex justify-end gap-2 pt-1">
        <BaseButton variant="secondary" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="save.isPending.value">Criar contato</BaseButton>
      </div>
    </form>
  </BaseDialog>
</template>
