<script setup>
/** Ficha da oportunidade: etapa, valores, vínculos, ganho/perda, contratos, timeline e tarefas. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Building2, FilePlus2, ListPlus, ThumbsDown, ThumbsUp, Trash2, User } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import InlineField from '@/components/ui/InlineField.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import CustomFieldValues from '@/features/custom-fields/CustomFieldValues.vue'
import LostReasonDialog from '@/features/pipeline/LostReasonDialog.vue'
import TaskList from '@/features/tasks/TaskList.vue'
import TimelineFeed from '@/features/timeline/TimelineFeed.vue'
import { contractsApi, opportunitiesApi, usersApi } from '@/lib/crm'
import {
  CONTRACT_STATUS,
  OPP_STATUS,
  errorMessage,
  fieldErrors,
  formatBRL,
  formatDate,
  parseBRL,
  timeAgo,
} from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const props = defineProps({
  id: { type: String, required: true },
  compact: { type: Boolean, default: false },
})
const emit = defineEmits(['deleted'])

const router = useRouter()
const toast = useToast()
const confirm = useConfirm()
const ui = useUiStore()
const qc = useQueryClient()

const query = useQuery({
  queryKey: computed(() => ['opportunities', props.id]),
  queryFn: () => opportunitiesApi.get(props.id),
})
const opp = computed(() => query.data.value)
const { data: users } = useQuery({ queryKey: ['users'], queryFn: usersApi, staleTime: 300_000 })
const contracts = useQuery({
  queryKey: computed(() => ['contracts', 'list', { opportunity_id: props.id }]),
  queryFn: () => contractsApi.list({ opportunity_id: props.id }),
})
const pipelines = computed(() => qc.getQueryData(['pipelines']) ?? [])
const stages = computed(
  () => pipelines.value.find((p) => p.id === opp.value?.pipeline.id)?.stages ?? [],
)
const errors = ref({})
const tab = ref('timeline')
const losing = ref(false)

function invalidate() {
  qc.invalidateQueries({ queryKey: ['opportunities'] })
  qc.invalidateQueries({ queryKey: ['dashboard'] })
}

const patch = useMutation({
  mutationFn: (body) => opportunitiesApi.update(props.id, body),
  onSuccess: async (res) => {
    errors.value = {}
    qc.setQueryData(['opportunities', props.id], res.opportunity)
    invalidate()
    if (res.suggest_contract) offerContract(res.opportunity)
  },
  onError: (err) => {
    errors.value = fieldErrors(err)
    toast.error(errorMessage(err))
  },
})
const save = (body) => patch.mutateAsync(body).catch(() => null)

async function offerContract(o) {
  const ok = await confirm({
    title: 'Oportunidade ganha! 🎉',
    message: `Quer gerar o contrato de “${o.title}” agora?`,
    confirmLabel: 'Gerar contrato',
    cancelLabel: 'Depois',
  })
  if (ok) ui.openCreate('contract', { opportunity: o })
}

function changeStage(stageId) {
  const stage = stages.value.find((s) => s.id === stageId)
  if (!stage || stage.id === opp.value.stage.id) return
  if (stage.kind === 'lost') losing.value = stage
  else save({ stage_id: stage.id })
}

const wonStage = computed(() => stages.value.find((s) => s.kind === 'won'))
const lostStage = computed(() => stages.value.find((s) => s.kind === 'lost'))
const firstOpen = computed(() => stages.value.find((s) => s.kind === 'open'))

const stageOptions = computed(() =>
  stages.value.map((s) => ({
    value: s.id,
    label: `${s.name}${s.kind === 'open' ? ` (${s.probability}%)` : ''}`,
  })),
)
const userOptions = computed(() => (users.value ?? []).map((u) => ({ value: u.id, label: u.name })))

function saveMoney(field, text) {
  const value = parseBRL(text)
  if (value === undefined) return toast.error('Valor inválido. Ex.: 1.500,00')
  save({ [field]: value })
}

const remove = useMutation({
  mutationFn: () => opportunitiesApi.remove(props.id),
  onSuccess: () => {
    invalidate()
    const id = props.id
    toast.info('Oportunidade excluída', {
      action: { label: 'Desfazer', onClick: () => opportunitiesApi.restore(id).then(invalidate) },
    })
    emit('deleted')
  },
})

async function askDelete() {
  const ok = await confirm({
    title: 'Excluir oportunidade?',
    message: `“${opp.value.title}” vai para a lixeira.`,
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate()
}

const weighted = computed(() => {
  if (!opp.value || opp.value.status !== 'open') return null
  const p = opp.value.stage.probability / 100
  return {
    value: opp.value.value ? Number(opp.value.value) * p : 0,
    mrr: opp.value.mrr ? Number(opp.value.mrr) * p : 0,
  }
})
</script>

<template>
  <div v-if="query.isPending.value" class="space-y-4 p-6">
    <SkeletonBlock class="h-12 w-1/2" />
    <SkeletonBlock class="h-40" />
  </div>
  <EmptyState
    v-else-if="query.isError.value"
    title="Oportunidade não encontrada"
    description="Ela pode ter sido excluída."
  >
    <BaseButton variant="secondary" size="sm" @click="router.push('/pipeline')">
      Ver pipeline
    </BaseButton>
  </EmptyState>

  <div v-else-if="opp" :class="compact ? 'p-5' : ''">
    <header class="flex flex-wrap items-start gap-4">
      <div class="min-w-0 flex-1">
        <p class="text-xs text-muted">{{ opp.pipeline.name }}</p>
        <h1 :class="compact ? 'text-xl font-light' : 'page-title'">{{ opp.title }}</h1>
        <div class="mt-2 flex flex-wrap items-center gap-2 text-sm">
          <StatusBadge :tone="opp.stage.color">{{ opp.stage.name }}</StatusBadge>
          <StatusBadge v-if="opp.status !== 'open'" :tone="OPP_STATUS[opp.status].tone">
            {{ OPP_STATUS[opp.status].label }}
          </StatusBadge>
          <span v-if="opp.value" class="tabular-nums">{{ formatBRL(opp.value) }}</span>
          <span v-if="opp.mrr" class="tabular-nums">
            {{ formatBRL(opp.mrr) }}<span class="text-xs text-muted">/mês</span>
          </span>
        </div>
        <p v-if="opp.status === 'lost' && opp.lost_reason" class="mt-2 text-sm text-danger-fg">
          Motivo da perda: {{ opp.lost_reason }}
        </p>
      </div>
      <div class="flex flex-wrap gap-2">
        <template v-if="opp.status === 'open'">
          <BaseButton
            v-if="wonStage"
            variant="secondary"
            size="sm"
            @click="save({ stage_id: wonStage.id })"
          >
            <ThumbsUp class="size-4 text-success" aria-hidden="true" /> Ganha
          </BaseButton>
          <BaseButton v-if="lostStage" variant="secondary" size="sm" @click="losing = lostStage">
            <ThumbsDown class="size-4 text-danger" aria-hidden="true" /> Perdida
          </BaseButton>
        </template>
        <BaseButton
          v-else-if="firstOpen"
          variant="secondary"
          size="sm"
          @click="save({ stage_id: firstOpen.id })"
        >
          Reabrir
        </BaseButton>
        <BaseButton
          v-if="opp.status === 'won'"
          size="sm"
          @click="ui.openCreate('contract', { opportunity: opp })"
        >
          <FilePlus2 class="size-4" aria-hidden="true" /> Gerar contrato
        </BaseButton>
        <BaseButton
          variant="secondary"
          size="sm"
          @click="
            ui.openCreate('task', {
              contact: opp.contact,
              company: opp.company,
              opportunity_id: opp.id,
            })
          "
        >
          <ListPlus class="size-4" aria-hidden="true" /> Tarefa
        </BaseButton>
        <BaseButton
          variant="ghost"
          size="icon"
          aria-label="Excluir oportunidade"
          @click="askDelete"
        >
          <Trash2 class="size-4" aria-hidden="true" />
        </BaseButton>
      </div>
    </header>

    <div class="mt-8 grid gap-8" :class="compact ? '' : 'lg:grid-cols-[360px_1fr]'">
      <section aria-label="Dados da oportunidade" class="space-y-6">
        <div>
          <h2 class="mb-1 text-[13px] font-normal text-muted">Dados</h2>
          <InlineField
            label="Título"
            :value="opp.title"
            :error="errors.title"
            @save="(v) => v && save({ title: v })"
          />
          <InlineField
            label="Etapa"
            type="select"
            :options="stageOptions"
            :value="opp.stage.id"
            @save="changeStage"
          />
          <InlineField
            label="Valor único"
            :value="
              opp.value
                ? Number(opp.value).toLocaleString('pt-BR', { minimumFractionDigits: 2 })
                : null
            "
            :display="opp.value ? formatBRL(opp.value) : null"
            @save="(v) => saveMoney('value', v)"
          />
          <InlineField
            label="Recorrente/mês"
            :value="
              opp.mrr ? Number(opp.mrr).toLocaleString('pt-BR', { minimumFractionDigits: 2 }) : null
            "
            :display="opp.mrr ? formatBRL(opp.mrr) : null"
            @save="(v) => saveMoney('mrr', v)"
          />
          <InlineField
            label="Previsão de fechamento"
            type="date"
            :value="opp.expected_close_date"
            :display="opp.expected_close_date ? formatDate(opp.expected_close_date) : null"
            @save="(v) => save({ expected_close_date: v })"
          />
          <InlineField
            label="Responsável"
            type="select"
            :options="userOptions"
            :value="opp.owner?.id ?? null"
            @save="(v) => save({ owner_id: v })"
          />
          <InlineField label="Origem" :value="opp.source" @save="(v) => save({ source: v })" />
          <InlineField
            label="Produtos/serviços"
            :value="opp.products.join(', ') || null"
            placeholder="Site, Tráfego pago…"
            @save="(v) => save({ products: (v ?? '').split(',') })"
          />
          <InlineField
            v-if="opp.status === 'lost'"
            label="Motivo da perda"
            :value="opp.lost_reason"
            @save="(v) => v && save({ lost_reason: v })"
          />
        </div>

        <div class="space-y-1.5 text-sm">
          <h2 class="mb-1 text-[13px] font-normal text-muted">Cliente</h2>
          <RouterLink
            v-if="opp.contact"
            :to="`/contatos/${opp.contact.id}`"
            class="flex items-center gap-2 rounded-md px-2 py-1 hover:bg-surface-muted"
          >
            <User class="size-4 text-muted" aria-hidden="true" /> {{ opp.contact.name }}
          </RouterLink>
          <RouterLink
            v-if="opp.company"
            :to="`/empresas/${opp.company.id}`"
            class="flex items-center gap-2 rounded-md px-2 py-1 hover:bg-surface-muted"
          >
            <Building2 class="size-4 text-muted" aria-hidden="true" /> {{ opp.company.name }}
          </RouterLink>
          <p v-if="!opp.contact && !opp.company" class="px-2 text-subtle">Sem cliente vinculado.</p>
        </div>

        <div v-if="weighted" class="rounded-lg border border-border p-3 text-sm">
          <p class="text-xs text-muted">Valor ponderado ({{ opp.stage.probability }}%)</p>
          <p class="mt-1 tabular-nums">
            {{ formatBRL(weighted.value) }}
            <span v-if="weighted.mrr" class="text-muted">+ {{ formatBRL(weighted.mrr) }}/mês</span>
          </p>
        </div>

        <CustomFieldValues
          entity="opportunity"
          :values="opp.custom_fields"
          :errors="errors"
          @save="(cf) => save({ custom_fields: cf })"
        />
        <InlineField
          label="Observações"
          type="textarea"
          :value="opp.notes"
          @save="(v) => save({ notes: v })"
        />
        <p class="text-xs text-subtle">
          Criada {{ timeAgo(opp.created_at) }}
          <template v-if="opp.stage_entered_at">
            · nesta etapa {{ timeAgo(opp.stage_entered_at) }}</template
          >
        </p>
      </section>

      <section aria-label="Atividades">
        <div class="mb-4 flex gap-4 border-b border-border" role="tablist">
          <button
            v-for="t in [
              ['timeline', 'Timeline'],
              ['tasks', 'Tarefas'],
              ['contracts', `Contratos (${contracts.data.value?.length ?? 0})`],
            ]"
            :key="t[0]"
            type="button"
            role="tab"
            :aria-selected="tab === t[0]"
            class="-mb-px border-b-2 pb-2.5 text-sm transition-colors duration-fast"
            :class="tab === t[0] ? 'border-brand text-fg' : 'border-transparent text-muted'"
            @click="tab = t[0]"
          >
            {{ t[1] }}
          </button>
        </div>
        <TimelineFeed v-if="tab === 'timeline'" :opportunity-id="opp.id" />
        <div v-else-if="tab === 'tasks'" class="card">
          <TaskList :filters="{ opportunity_id: opp.id, status: 'open' }" hide-links />
        </div>
        <div v-else class="card divide-y divide-border">
          <RouterLink
            v-for="c in contracts.data.value ?? []"
            :key="c.id"
            :to="`/contratos/${c.id}`"
            class="flex items-center gap-3 px-4 py-3 hover:bg-surface"
          >
            <span class="flex-1 text-sm">{{ c.number }} — {{ c.title }}</span>
            <StatusBadge :tone="CONTRACT_STATUS[c.status].tone">
              {{ CONTRACT_STATUS[c.status].label }}
            </StatusBadge>
          </RouterLink>
          <div
            v-if="!contracts.data.value?.length"
            class="px-4 py-8 text-center text-sm text-muted"
          >
            Nenhum contrato.
            <button
              type="button"
              class="text-brand hover:underline"
              @click="ui.openCreate('contract', { opportunity: opp })"
            >
              Gerar contrato
            </button>
          </div>
        </div>
      </section>
    </div>

    <LostReasonDialog
      :open="Boolean(losing)"
      :title="opp.title"
      @close="losing = false"
      @confirm="
        (reason) => {
          save({ stage_id: losing.id, lost_reason: reason })
          losing = false
        }
      "
    />
  </div>
</template>
