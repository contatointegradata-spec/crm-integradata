<script setup>
/** Templates de contrato (editor com variáveis) e cláusulas reutilizáveis. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { FilePlus2, Plus, Sparkles, Trash2 } from 'lucide-vue-next'
import { computed, reactive, ref, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import RichTextEditor from '@/components/ui/RichTextEditor.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { clausesApi, contractVariablesApi, templatesApi } from '@/lib/crm'
import { CONTRACT_TYPE, errorMessage, timeAgo, toOptions } from '@/lib/format'

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()

const mode = ref('templates') // templates | clauses
const { data: templates } = useQuery({
  queryKey: ['contract-templates'],
  queryFn: () => templatesApi.list(),
})
const { data: clauses } = useQuery({
  queryKey: ['contract-clauses'],
  queryFn: () => clausesApi.list(),
})
const { data: variables } = useQuery({
  queryKey: ['contract-variables'],
  queryFn: contractVariablesApi,
  staleTime: Infinity,
})

const items = computed(() => (mode.value === 'templates' ? templates.value : clauses.value) ?? [])
const selectedId = ref(null)
const form = reactive({ name: '', description: '', contract_type: null, body_html: '' })
const dirty = ref(false)

function load(item) {
  selectedId.value = item?.id ?? 'new'
  Object.assign(form, {
    name: item ? (item.name ?? item.title) : '',
    description: item?.description ?? '',
    contract_type: item?.contract_type ?? null,
    body_html: item?.body_html ?? '',
  })
  dirty.value = false
}
watch(mode, () => (selectedId.value = null))
watch(form, () => (dirty.value = true), { deep: true })

const api = computed(() => (mode.value === 'templates' ? templatesApi : clausesApi))
const key = computed(() =>
  mode.value === 'templates' ? ['contract-templates'] : ['contract-clauses'],
)
const body = () =>
  mode.value === 'templates'
    ? {
        name: form.name,
        description: form.description,
        contract_type: form.contract_type,
        body_html: form.body_html,
      }
    : { title: form.name, body_html: form.body_html }

const save = useMutation({
  mutationFn: () =>
    selectedId.value === 'new'
      ? api.value.create(body())
      : api.value.update(selectedId.value, body()),
  onSuccess: (item) => {
    qc.invalidateQueries({ queryKey: key.value })
    selectedId.value = item.id
    setTimeout(() => (dirty.value = false))
    toast.success('Salvo')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
const remove = useMutation({
  mutationFn: (id) => api.value.remove(id),
  onSuccess: () => {
    qc.invalidateQueries({ queryKey: key.value })
    selectedId.value = null
  },
})
const starter = useMutation({
  mutationFn: templatesApi.starter,
  onSuccess: (t) => {
    qc.invalidateQueries({ queryKey: ['contract-templates'] })
    load(t)
    toast.success('Modelo inicial criado. Revise o texto com seu jurídico antes de usar.')
  },
  onError: (err) => toast.error(errorMessage(err)),
})

async function askRemove() {
  const ok = await confirm({
    title: 'Excluir?',
    message: 'Contratos já gerados não mudam (cada um guarda o próprio texto).',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(selectedId.value)
}
</script>

<template>
  <div>
    <div class="mb-4 flex flex-wrap items-center gap-1" role="tablist">
      <button
        v-for="[k, l] in [
          ['templates', 'Templates'],
          ['clauses', 'Cláusulas reutilizáveis'],
        ]"
        :key="k"
        type="button"
        role="tab"
        :aria-selected="mode === k"
        class="h-8 rounded-full border px-3 text-[13px]"
        :class="
          mode === k
            ? 'border-brand bg-brand-soft text-brand-fg'
            : 'border-border text-muted hover:text-fg'
        "
        @click="mode = k"
      >
        {{ l }}
      </button>
    </div>

    <div v-if="!selectedId" class="space-y-3">
      <ul class="divide-y divide-border rounded-lg border border-border">
        <li v-for="item in items" :key="item.id">
          <button
            type="button"
            class="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-surface"
            @click="load(item)"
          >
            <span class="flex-1">
              <span class="block text-sm">{{ item.name ?? item.title }}</span>
              <span v-if="item.description" class="block text-xs text-muted">{{
                item.description
              }}</span>
            </span>
            <span v-if="item.updated_at" class="text-xs text-subtle"
              >editado {{ timeAgo(item.updated_at) }}</span
            >
          </button>
        </li>
        <li v-if="!items.length" class="px-4 py-8 text-center text-sm text-muted">
          {{ mode === 'templates' ? 'Nenhum template ainda.' : 'Nenhuma cláusula ainda.' }}
        </li>
      </ul>
      <div class="flex flex-wrap gap-2">
        <BaseButton size="sm" @click="load(null)">
          <Plus class="size-4" aria-hidden="true" />
          {{ mode === 'templates' ? 'Novo template' : 'Nova cláusula' }}
        </BaseButton>
        <BaseButton
          v-if="mode === 'templates'"
          size="sm"
          variant="secondary"
          :loading="starter.isPending.value"
          @click="starter.mutate()"
        >
          <Sparkles class="size-4" aria-hidden="true" /> Criar modelo inicial de prestação de
          serviços
        </BaseButton>
      </div>
    </div>

    <form v-else class="space-y-4" @submit.prevent="save.mutate()">
      <button type="button" class="text-[13px] text-muted hover:text-fg" @click="selectedId = null">
        ← Voltar para a lista
      </button>
      <div class="grid gap-4 sm:grid-cols-2">
        <BaseInput
          v-model="form.name"
          :label="mode === 'templates' ? 'Nome do template' : 'Título da cláusula'"
          required
        />
        <BaseSelect
          v-if="mode === 'templates'"
          v-model="form.contract_type"
          label="Tipo padrão"
          placeholder="—"
          :options="toOptions(CONTRACT_TYPE)"
        />
        <BaseInput
          v-if="mode === 'templates'"
          v-model="form.description"
          label="Descrição"
          class="sm:col-span-2"
        />
      </div>
      <p class="text-xs text-muted">
        Use “Inserir variável” para dados que mudam a cada contrato, como
        <code v-pre>{{ empresa.razao_social }}</code> e <code v-pre>{{ valor }}</code>. Elas são
        preenchidas ao gerar o contrato.
      </p>
      <RichTextEditor
        v-model="form.body_html"
        :variables="variables ?? []"
        :clauses="mode === 'templates' ? (clauses ?? []) : []"
        :aria-label="mode === 'templates' ? 'Texto do template' : 'Texto da cláusula'"
        :min-height="mode === 'templates' ? '480px' : '220px'"
      />
      <div class="flex items-center gap-2">
        <BaseButton type="submit" :disabled="!form.name.trim()" :loading="save.isPending.value">
          <FilePlus2 class="size-4" aria-hidden="true" /> Salvar
        </BaseButton>
        <span v-if="dirty" class="text-xs text-muted">Alterações não salvas</span>
        <BaseButton
          v-if="selectedId !== 'new'"
          type="button"
          variant="ghost"
          class="ml-auto text-danger-fg"
          @click="askRemove"
        >
          <Trash2 class="size-4" aria-hidden="true" /> Excluir
        </BaseButton>
      </div>
    </form>
  </div>
</template>
