<script setup>
/** Configurar pipelines e etapas: nome, cor, probabilidade, tipo (aberta/ganha/perdida), ordem. */
import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { ArrowDown, ArrowUp, Archive, Plus, Trash2 } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { usePipelines } from '@/composables/usePipelines'
import { useToast } from '@/composables/useToast'
import { pipelinesApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const COLORS = [
  ['neutral', 'Cinza'],
  ['brand', 'Grafite'],
  ['info', 'Azul'],
  ['success', 'Verde'],
  ['warning', 'Laranja'],
  ['danger', 'Vermelho'],
]
const KINDS = [
  ['open', 'Aberta'],
  ['won', 'Ganha'],
  ['lost', 'Perdida'],
]

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const { pipelines, current } = usePipelines()

const selectedId = ref(null)
watch(current, (p) => (selectedId.value ??= p?.id), { immediate: true })
const pipeline = computed(() => pipelines.value.find((p) => p.id === selectedId.value))

const refresh = () => {
  qc.invalidateQueries({ queryKey: ['pipelines'] })
  qc.invalidateQueries({ queryKey: ['opportunities'] })
}
const onError = (err) => toast.error(errorMessage(err))

const createPipeline = useMutation({
  mutationFn: (name) => pipelinesApi.create({ name }),
  onSuccess: (p) => {
    refresh()
    selectedId.value = p.id
    newPipeline.value = ''
  },
  onError,
})
const updatePipeline = useMutation({
  mutationFn: ({ id, ...body }) => pipelinesApi.update(id, body),
  onSuccess: refresh,
  onError,
})
const updateStage = useMutation({
  mutationFn: ({ id, ...body }) => pipelinesApi.updateStage(id, body),
  onSuccess: refresh,
  onError,
})
const addStage = useMutation({
  mutationFn: (name) =>
    pipelinesApi.addStage(pipeline.value.id, { name, probability: 50, color: 'brand' }),
  onSuccess: () => {
    refresh()
    newStage.value = ''
  },
  onError,
})
const reorder = useMutation({
  mutationFn: (ids) => pipelinesApi.reorderStages(pipeline.value.id, ids),
  onSuccess: refresh,
  onError,
})
const removeStage = useMutation({
  mutationFn: ({ id, moveTo }) => pipelinesApi.removeStage(id, moveTo),
  onSuccess: refresh,
  onError: async (err, vars) => {
    if (err.code !== 'stage_in_use') return onError(err)
    // Pergunta para onde mover as oportunidades da etapa excluída
    const target = pipeline.value.stages.find((s) => s.kind === 'open' && s.id !== vars.id)
    const ok = await confirm({
      title: 'Etapa com oportunidades',
      message: `${err.message} Elas serão movidas para “${target?.name}”.`,
      confirmLabel: 'Mover e excluir',
      danger: true,
    })
    if (ok && target) removeStage.mutate({ id: vars.id, moveTo: target.id })
  },
})

const newPipeline = ref('')
const newStage = ref('')

function move(index, delta) {
  const ids = pipeline.value.stages.map((s) => s.id)
  const [item] = ids.splice(index, 1)
  ids.splice(index + delta, 0, item)
  reorder.mutate(ids)
}

function rename(stage, event) {
  const name = event.target.value.trim()
  if (name && name !== stage.name) updateStage.mutate({ id: stage.id, name })
  else event.target.value = stage.name
}

async function askRemove(stage) {
  const ok = await confirm({
    title: `Excluir a etapa “${stage.name}”?`,
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) removeStage.mutate({ id: stage.id })
}

async function archive() {
  const ok = await confirm({
    title: `Arquivar “${pipeline.value.name}”?`,
    message: 'Some do seletor de pipelines. As oportunidades continuam salvas.',
    confirmLabel: 'Arquivar',
  })
  if (ok) {
    updatePipeline.mutate({ id: pipeline.value.id, is_archived: true })
    selectedId.value = pipelines.value.find((p) => p.id !== pipeline.value.id)?.id ?? null
  }
}
</script>

<template>
  <div class="space-y-6">
    <div class="flex flex-wrap items-center gap-2">
      <button
        v-for="p in pipelines"
        :key="p.id"
        type="button"
        class="h-8 rounded-full border px-3 text-[13px]"
        :class="
          p.id === selectedId
            ? 'border-brand bg-brand-soft text-brand-fg'
            : 'border-border text-muted hover:text-fg'
        "
        :aria-pressed="p.id === selectedId"
        @click="selectedId = p.id"
      >
        {{ p.name }}
      </button>
      <form
        class="flex gap-1"
        @submit.prevent="newPipeline.trim() && createPipeline.mutate(newPipeline.trim())"
      >
        <input
          v-model="newPipeline"
          type="text"
          placeholder="Novo pipeline…"
          aria-label="Nome do novo pipeline"
          class="h-8 w-40 rounded-md border border-border px-2.5 text-[13px] font-light focus:border-brand focus:outline-none"
        />
        <BaseButton type="submit" size="sm" variant="secondary" :disabled="!newPipeline.trim()">
          <Plus class="size-3.5" aria-hidden="true" />
        </BaseButton>
      </form>
    </div>

    <div v-if="pipeline" class="space-y-4">
      <div class="flex flex-wrap items-center gap-2">
        <input
          :value="pipeline.name"
          type="text"
          aria-label="Nome do pipeline"
          class="h-9 flex-1 rounded-md border border-transparent px-2 text-base font-light hover:border-border focus:border-brand focus:outline-none"
          @keydown.enter.prevent="$event.target.blur()"
          @blur="
            (e) =>
              e.target.value.trim() &&
              e.target.value.trim() !== pipeline.name &&
              updatePipeline.mutate({ id: pipeline.id, name: e.target.value.trim() })
          "
        />
        <BaseButton v-if="pipelines.length > 1" variant="ghost" size="sm" @click="archive">
          <Archive class="size-4" aria-hidden="true" /> Arquivar
        </BaseButton>
      </div>

      <ul class="divide-y divide-border rounded-lg border border-border">
        <li
          v-for="(stage, i) in pipeline.stages"
          :key="stage.id"
          class="flex flex-wrap items-center gap-2 px-3 py-2.5"
        >
          <div class="flex flex-col">
            <button
              type="button"
              class="rounded p-0.5 text-subtle hover:text-fg disabled:opacity-30"
              :disabled="i === 0"
              :aria-label="`Subir ${stage.name}`"
              @click="move(i, -1)"
            >
              <ArrowUp class="size-3.5" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="rounded p-0.5 text-subtle hover:text-fg disabled:opacity-30"
              :disabled="i === pipeline.stages.length - 1"
              :aria-label="`Descer ${stage.name}`"
              @click="move(i, 1)"
            >
              <ArrowDown class="size-3.5" aria-hidden="true" />
            </button>
          </div>
          <StatusBadge :tone="stage.color" class="shrink-0">●</StatusBadge>
          <input
            :value="stage.name"
            type="text"
            :aria-label="`Nome da etapa ${stage.name}`"
            class="h-8 min-w-[140px] flex-1 rounded-md border border-transparent px-2 text-sm hover:border-border focus:border-brand focus:outline-none"
            @keydown.enter.prevent="$event.target.blur()"
            @blur="rename(stage, $event)"
          />
          <select
            :value="stage.kind"
            :aria-label="`Tipo da etapa ${stage.name}`"
            class="h-8 rounded-md border border-border px-2 text-[13px] font-light"
            @change="updateStage.mutate({ id: stage.id, kind: $event.target.value })"
          >
            <option v-for="[v, l] in KINDS" :key="v" :value="v">{{ l }}</option>
          </select>
          <label class="flex items-center gap-1 text-[13px] text-muted">
            <input
              :value="stage.probability"
              type="number"
              min="0"
              max="100"
              :aria-label="`Probabilidade da etapa ${stage.name}`"
              class="h-8 w-16 rounded-md border border-border px-2 text-right text-[13px] font-light tabular-nums"
              @change="
                updateStage.mutate({
                  id: stage.id,
                  probability: Math.min(100, Math.max(0, Number($event.target.value) || 0)),
                })
              "
            />
            %
          </label>
          <select
            :value="stage.color"
            :aria-label="`Cor da etapa ${stage.name}`"
            class="h-8 rounded-md border border-border px-2 text-[13px] font-light"
            @change="updateStage.mutate({ id: stage.id, color: $event.target.value })"
          >
            <option v-for="[v, l] in COLORS" :key="v" :value="v">{{ l }}</option>
          </select>
          <button
            type="button"
            class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-danger"
            :aria-label="`Excluir etapa ${stage.name}`"
            @click="askRemove(stage)"
          >
            <Trash2 class="size-4" aria-hidden="true" />
          </button>
        </li>
      </ul>
      <form
        class="flex gap-2"
        @submit.prevent="newStage.trim() && addStage.mutate(newStage.trim())"
      >
        <input
          v-model="newStage"
          type="text"
          placeholder="Nova etapa (entra antes de Ganho/Perdido)"
          aria-label="Nome da nova etapa"
          class="h-9 flex-1 rounded-md border border-border px-3 text-sm font-light focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
        />
        <BaseButton type="submit" :disabled="!newStage.trim()">Adicionar etapa</BaseButton>
      </form>
      <p class="text-xs text-muted">
        A probabilidade alimenta a previsão ponderada. Etapas “Ganha” e “Perdida” fecham a
        oportunidade (a perdida pede o motivo).
      </p>
    </div>
  </div>
</template>
