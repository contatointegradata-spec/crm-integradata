<script setup>
/**
 * Catálogo de serviços (era a aba "Serviços" da planilha). O agente do WhatsApp consulta esta
 * lista (`GET /services?active=true`) para explicar o que a Integradata faz e os preços.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { reactive, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import MoneyInput from '@/components/ui/MoneyInput.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { servicesApi } from '@/lib/crm'
import { errorMessage, formatBRL } from '@/lib/format'

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const { data: services, isPending } = useQuery({
  queryKey: ['services'],
  queryFn: () => servicesApi.list(),
})

const blank = () => ({
  name: '',
  category: '',
  description: '',
  price_from: null,
  price_note: '',
  duration: '',
  is_active: true,
})
const editing = ref(null) // null = fechado; {} = novo
const form = reactive(blank())
const error = ref('')

function open(item) {
  error.value = ''
  Object.assign(form, blank(), item ?? {})
  editing.value = item ?? {}
}

const save = useMutation({
  mutationFn: () => {
    const { id: _id, ...rest } = form
    const body = Object.fromEntries(
      Object.entries(rest)
        .filter(([k]) => k in blank())
        .map(([k, v]) => [k, v === '' ? null : v]),
    )
    return editing.value?.id ? servicesApi.update(editing.value.id, body) : servicesApi.create(body)
  },
  onSuccess: () => {
    qc.invalidateQueries({ queryKey: ['services'] })
    editing.value = null
  },
  onError: (err) => (error.value = errorMessage(err)),
})
const remove = useMutation({
  mutationFn: (id) => servicesApi.remove(id),
  onSuccess: () => qc.invalidateQueries({ queryKey: ['services'] }),
  onError: (err) => toast.error(errorMessage(err)),
})

async function askRemove(s) {
  const ok = await confirm({
    title: `Excluir “${s.name}”?`,
    message: 'O agente do WhatsApp deixa de oferecer este serviço. Para só esconder, desative.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(s.id)
}
</script>

<template>
  <div>
    <div class="mb-4 flex items-center justify-between gap-3">
      <p class="text-sm text-muted">
        O agente do WhatsApp usa esta lista para responder sobre serviços e preços.
      </p>
      <BaseButton size="sm" @click="open(null)">
        <Plus class="size-4" aria-hidden="true" /> Novo serviço
      </BaseButton>
    </div>
    <p v-if="isPending" class="text-sm text-muted">Carregando…</p>
    <p
      v-else-if="!services?.length"
      class="rounded-lg border border-dashed border-border-strong p-6 text-sm text-muted"
    >
      Nenhum serviço ainda. Cadastre aqui ou migre a aba "Serviços" da planilha pelo n8n.
    </p>
    <ul v-else class="divide-y divide-border rounded-lg border border-border">
      <li v-for="s in services" :key="s.id" class="flex items-start gap-3 px-4 py-3">
        <div class="min-w-0 flex-1">
          <div class="flex flex-wrap items-center gap-2">
            <span class="text-sm">{{ s.name }}</span>
            <StatusBadge v-if="s.category">{{ s.category }}</StatusBadge>
            <StatusBadge v-if="!s.is_active" tone="warning">Inativo</StatusBadge>
          </div>
          <p v-if="s.description" class="mt-0.5 line-clamp-2 text-[13px] text-muted">
            {{ s.description }}
          </p>
          <p
            v-if="s.price_from || s.price_note || s.duration"
            class="mt-0.5 text-[12px] text-subtle"
          >
            <template v-if="s.price_from">A partir de {{ formatBRL(s.price_from) }}</template>
            <template v-if="s.price_note"> · {{ s.price_note }}</template>
            <template v-if="s.duration"> · {{ s.duration }}</template>
          </p>
        </div>
        <BaseButton variant="ghost" size="icon" :aria-label="`Editar ${s.name}`" @click="open(s)">
          <Pencil class="size-4" aria-hidden="true" />
        </BaseButton>
        <BaseButton
          variant="ghost"
          size="icon"
          :aria-label="`Excluir ${s.name}`"
          @click="askRemove(s)"
        >
          <Trash2 class="size-4" aria-hidden="true" />
        </BaseButton>
      </li>
    </ul>

    <BaseDialog
      :open="editing !== null"
      :title="editing?.id ? 'Editar serviço' : 'Novo serviço'"
      @close="editing = null"
    >
      <form class="space-y-3" @submit.prevent="save.mutate()">
        <BaseInput v-model="form.name" label="Nome" maxlength="100" required />
        <BaseInput v-model="form.category" label="Categoria" maxlength="60" />
        <BaseTextarea v-model="form.description" label="Descrição" :rows="3" />
        <div class="grid gap-3 sm:grid-cols-2">
          <MoneyInput v-model="form.price_from" label="Preço a partir de" />
          <BaseInput
            v-model="form.duration"
            label="Prazo"
            maxlength="60"
            placeholder="2 a 4 semanas"
          />
        </div>
        <BaseInput
          v-model="form.price_note"
          label="Observação de preço"
          maxlength="200"
          placeholder="Ex.: + R$ 200/mês de manutenção"
        />
        <BaseCheckbox v-model="form.is_active" label="Ativo (o agente pode oferecer)" />
        <p v-if="error" role="alert" class="text-sm text-danger">{{ error }}</p>
        <div class="flex justify-end gap-2 pt-2">
          <BaseButton variant="secondary" @click="editing = null">Cancelar</BaseButton>
          <BaseButton type="submit" :loading="save.isPending.value">Salvar</BaseButton>
        </div>
      </form>
    </BaseDialog>
  </div>
</template>
