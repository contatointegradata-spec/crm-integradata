<script setup>
/**
 * Kanban do pipeline com arrastar e soltar (SortableJS).
 *
 * Como funciona o arrasto: o Sortable mexe no DOM, mas quem manda na tela é o Vue.
 * Então, ao soltar, devolvemos o card ao lugar original no DOM e atualizamos o estado
 * (otimista); o Vue redesenha. Se a API recusar, recarregamos a lista (rollback).
 */
import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { Plus } from 'lucide-vue-next'
import Sortable from 'sortablejs'
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import LostReasonDialog from '@/features/pipeline/LostReasonDialog.vue'
import OpportunityCard from '@/features/pipeline/OpportunityCard.vue'
import { opportunitiesApi } from '@/lib/crm'
import { errorMessage, formatBRL } from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const props = defineProps({
  pipeline: { type: Object, required: true },
  opportunities: { type: Array, required: true },
  queryKey: { type: Array, required: true },
})
const emit = defineEmits(['open'])

const ui = useUiStore()
const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()

// Estado local por coluna: { [stageId]: [opp, ...] } na ordem do kanban
const columns = ref({})
let dragging = false

function rebuild() {
  const map = Object.fromEntries(props.pipeline.stages.map((s) => [s.id, []]))
  for (const opp of props.opportunities) map[opp.stage.id]?.push(opp)
  columns.value = map
}
watch(
  () => [props.opportunities, props.pipeline],
  () => !dragging && rebuild(),
  {
    immediate: true,
  },
)

const totals = computed(() =>
  Object.fromEntries(
    Object.entries(columns.value).map(([id, list]) => [
      id,
      {
        value: list.reduce((s, o) => s + Number(o.value ?? 0), 0),
        mrr: list.reduce((s, o) => s + Number(o.mrr ?? 0), 0),
      },
    ]),
  ),
)

// --- mover
const pendingLost = ref(null) // { opp, toStage, index } aguardando o motivo

const move = useMutation({
  mutationFn: ({ opp, toStage, beforeId, lostReason }) =>
    opportunitiesApi.move(opp.id, {
      stage_id: toStage.id,
      before_id: beforeId,
      lost_reason: lostReason,
    }),
  onSuccess: async (res) => {
    qc.setQueryData(['opportunities', res.opportunity.id], res.opportunity)
    qc.invalidateQueries({ queryKey: props.queryKey })
    qc.invalidateQueries({ queryKey: ['dashboard'] })
    qc.invalidateQueries({ queryKey: ['forecast'] })
    if (res.suggest_contract) {
      const ok = await confirm({
        title: 'Oportunidade ganha! 🎉',
        message: `Quer gerar o contrato de “${res.opportunity.title}” agora? Os dados do cliente e os valores já vêm preenchidos.`,
        confirmLabel: 'Gerar contrato',
        cancelLabel: 'Depois',
      })
      if (ok) ui.openCreate('contract', { opportunity: res.opportunity })
    }
  },
  onError: (err) => {
    toast.error(errorMessage(err))
    qc.invalidateQueries({ queryKey: props.queryKey }) // volta ao estado do servidor
  },
})

function applyMove(opp, toStage, index, lostReason) {
  const fromList = columns.value[opp.stage.id]
  const toList = columns.value[toStage.id]
  fromList.splice(fromList.indexOf(opp), 1)
  const updated = { ...opp, stage: toStage, status: toStage.kind }
  toList.splice(index, 0, updated)
  const beforeId = toList[index + 1]?.id ?? null
  move.mutate({ opp, toStage, beforeId, lostReason })
}

function onEnd(evt) {
  dragging = false
  const { item, from, to, oldIndex, newIndex } = evt
  // Desfaz a mudança de DOM do Sortable; o Vue redesenha a partir do estado.
  to.removeChild(item)
  from.insertBefore(item, from.children[oldIndex] ?? null)

  const fromStage = props.pipeline.stages.find((s) => s.id === from.dataset.stageId)
  const toStage = props.pipeline.stages.find((s) => s.id === to.dataset.stageId)
  const opp = columns.value[fromStage.id][oldIndex]
  if (!opp || (fromStage.id === toStage.id && oldIndex === newIndex)) return
  if (toStage.kind === 'lost' && fromStage.id !== toStage.id) {
    pendingLost.value = { opp, toStage, index: newIndex }
    return
  }
  applyMove(opp, toStage, newIndex)
}

// --- liga o Sortable em cada coluna
const lists = ref({})
let sortables = []

function setup() {
  sortables.forEach((s) => s.destroy())
  sortables = Object.values(lists.value)
    .filter(Boolean)
    .map((el) =>
      Sortable.create(el, {
        group: `pipeline-${props.pipeline.id}`,
        animation: 160,
        ghostClass: 'kanban-ghost',
        chosenClass: 'kanban-chosen',
        // Arrasto por eventos de ponteiro (não o drag & drop nativo do HTML5): mesmo
        // comportamento no mouse, no toque e nos testes automatizados.
        forceFallback: true,
        fallbackTolerance: 4,
        scroll: true,
        bubbleScroll: true,
        delay: 120, // no celular, segurar para arrastar (não atrapalha a rolagem)
        delayOnTouchOnly: true,
        onStart: () => (dragging = true),
        onEnd,
      }),
    )
}
// Recria quando muda o pipeline ou as etapas (etapa nova precisa de Sortable também)
watch(
  () => props.pipeline.stages.map((st) => st.id).join(),
  () => nextTick(setup),
  { immediate: true },
)
onBeforeUnmount(() => sortables.forEach((s) => s.destroy()))

function newInStage(stage) {
  ui.openCreate('opportunity', { pipeline_id: props.pipeline.id, stage_id: stage.id })
}
</script>

<template>
  <div class="flex gap-3 overflow-x-auto pb-4" role="list" aria-label="Etapas do pipeline">
    <section
      v-for="stage in pipeline.stages"
      :key="stage.id"
      role="listitem"
      :aria-label="`${stage.name}: ${columns[stage.id]?.length ?? 0} oportunidade(s)`"
      class="flex w-[256px] shrink-0 flex-col rounded-lg bg-surface"
    >
      <header class="px-3 pb-2 pt-3">
        <div class="flex items-center gap-2">
          <StatusBadge :tone="stage.color">{{ stage.name }}</StatusBadge>
          <span class="text-xs tabular-nums text-muted">{{ columns[stage.id]?.length ?? 0 }}</span>
          <span v-if="stage.kind === 'open'" class="ml-auto text-[11px] text-subtle">
            {{ stage.probability }}%
          </span>
          <button
            v-if="stage.kind === 'open'"
            type="button"
            class="rounded p-0.5 text-subtle hover:bg-surface-muted hover:text-fg"
            :aria-label="`Nova oportunidade em ${stage.name}`"
            @click="newInStage(stage)"
          >
            <Plus class="size-3.5" aria-hidden="true" />
          </button>
        </div>
        <p
          v-if="totals[stage.id]?.value || totals[stage.id]?.mrr"
          class="mt-1.5 text-xs tabular-nums text-muted"
        >
          <span v-if="totals[stage.id].value">{{
            formatBRL(totals[stage.id].value, { compact: true })
          }}</span>
          <span v-if="totals[stage.id].value && totals[stage.id].mrr"> · </span>
          <span v-if="totals[stage.id].mrr">
            {{ formatBRL(totals[stage.id].mrr, { compact: true }) }}/mês
          </span>
        </p>
      </header>
      <div
        :ref="(el) => (lists[stage.id] = el)"
        :data-stage-id="stage.id"
        class="flex min-h-24 flex-1 flex-col gap-2 px-2 pb-3"
      >
        <OpportunityCard
          v-for="opp in columns[stage.id]"
          :key="opp.id"
          :opp="opp"
          @open="emit('open', $event)"
        />
      </div>
    </section>
  </div>

  <LostReasonDialog
    :open="Boolean(pendingLost)"
    :title="pendingLost?.opp.title"
    @close="pendingLost = null"
    @confirm="
      (reason) => {
        const p = pendingLost
        pendingLost = null
        applyMove(p.opp, p.toStage, p.index, reason)
      }
    "
  />
</template>

<style>
/* Card fantasma enquanto arrasta */
.kanban-ghost {
  opacity: 0.35;
}
.kanban-chosen {
  box-shadow: var(--shadow-popover);
}
</style>
