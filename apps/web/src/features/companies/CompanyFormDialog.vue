<script setup>
import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import { useToast } from '@/composables/useToast'
import TagList from '@/features/tags/TagList.vue'
import TagPicker from '@/features/tags/TagPicker.vue'
import { companiesApi } from '@/lib/crm'
import { COMPANY_SIZE, UFS, errorMessage, fieldErrors } from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  defaults: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['close', 'created'])

const router = useRouter()
const toast = useToast()
const qc = useQueryClient()

const empty = () => ({
  name: '',
  cnpj: '',
  phone: '',
  email: '',
  website: '',
  instagram: '',
  segment: '',
  size: null,
  city: '',
  state: null,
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

const sizeOptions = Object.entries(COMPANY_SIZE).map(([value, label]) => ({ value, label }))
const ufOptions = UFS.map((uf) => ({ value: uf, label: uf }))

const save = useMutation({
  mutationFn: () => companiesApi.create({ ...form }),
  onSuccess: (company) => {
    qc.invalidateQueries({ queryKey: ['companies'] })
    toast.success('Empresa criada', {
      action: { label: 'Abrir', onClick: () => router.push(`/empresas/${company.id}`) },
    })
    emit('created', company)
    emit('close')
  },
  onError: (err) => {
    errors.value = fieldErrors(err)
    if (err.code === 'duplicate_cnpj') duplicate.value = err.details
    else toast.error(errorMessage(err)) // sempre avisa: o erro pode ser de um campo sem destaque na tela
  },
})
</script>

<template>
  <BaseDialog :open="open" title="Nova empresa" width="max-w-xl" @close="emit('close')">
    <form class="space-y-4" novalidate @submit.prevent="save.mutate()">
      <BaseInput
        v-model="form.name"
        label="Nome (fantasia)"
        required
        autocomplete="off"
        :error="errors.name"
      />
      <div class="grid gap-4 sm:grid-cols-2">
        <BaseInput
          v-model="form.cnpj"
          label="CNPJ"
          placeholder="00.000.000/0000-00"
          :error="errors.cnpj"
        />
        <BaseInput v-model="form.segment" label="Segmento / nicho" placeholder="Estética, agro…" />
        <BaseInput v-model="form.phone" label="Telefone" type="tel" :error="errors.phone" />
        <BaseInput v-model="form.email" label="E-mail" type="email" :error="errors.email" />
        <BaseInput
          v-model="form.website"
          label="Site"
          placeholder="exemplo.com.br"
          :error="errors.website"
        />
        <BaseInput
          v-model="form.instagram"
          label="Instagram"
          placeholder="@perfil"
          :error="errors.instagram"
        />
        <BaseInput v-model="form.city" label="Cidade" />
        <div class="grid grid-cols-2 gap-3">
          <BaseSelect v-model="form.state" label="UF" placeholder="—" :options="ufOptions" />
          <BaseSelect v-model="form.size" label="Porte" placeholder="—" :options="sizeOptions" />
        </div>
      </div>
      <div class="flex flex-wrap items-center gap-1.5">
        <TagList v-model="form.tag_ids" removable />
        <TagPicker v-model="form.tag_ids" />
      </div>
      <p
        v-if="duplicate"
        role="alert"
        class="rounded-md border border-warning/30 bg-warning-soft px-3 py-2.5 text-[13px] text-warning-fg"
      >
        Este CNPJ já está cadastrado:
        <RouterLink :to="`/empresas/${duplicate.id}`" class="underline" @click="emit('close')">
          {{ duplicate.name }}
        </RouterLink>
      </p>
      <div class="flex justify-end gap-2 pt-1">
        <BaseButton variant="secondary" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="save.isPending.value">Criar empresa</BaseButton>
      </div>
    </form>
  </BaseDialog>
</template>
