<script setup>
/**
 * Contrato: status com os próximos passos, documento (pré-visualização / edição / PDF),
 * dados com edição inline, parcelas, versões e timeline.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import {
  AlertTriangle,
  Building2,
  Download,
  FileText,
  History,
  ListPlus,
  Pencil,
  RefreshCw,
  SquareKanban,
  Trash2,
  User,
} from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import InlineField from '@/components/ui/InlineField.vue'
import RichTextEditor from '@/components/ui/RichTextEditor.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import InstallmentsTable from '@/features/contracts/InstallmentsTable.vue'
import CustomFieldValues from '@/features/custom-fields/CustomFieldValues.vue'
import TimelineFeed from '@/features/timeline/TimelineFeed.vue'
import { clausesApi, contractVariablesApi, contractsApi } from '@/lib/crm'
import {
  CONTRACT_ACTION,
  CONTRACT_STATUS,
  CONTRACT_TYPE,
  PAYMENT_METHOD,
  READJUSTMENT_INDEX,
  errorMessage,
  fieldErrors,
  formatBRL,
  formatDate,
  formatDateTime,
  parseBRL,
  timeAgo,
  toOptions,
} from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const props = defineProps({ id: { type: String, required: true } })

const router = useRouter()
const toast = useToast()
const confirm = useConfirm()
const ui = useUiStore()
const qc = useQueryClient()

const query = useQuery({
  queryKey: computed(() => ['contracts', props.id]),
  queryFn: () => contractsApi.get(props.id),
})
const c = computed(() => query.data.value)
const editable = computed(() => ['draft', 'sent'].includes(c.value?.status))
const tab = ref('document')
const errors = ref({})

function setRecord(record) {
  qc.setQueryData(['contracts', record.id], record)
  qc.invalidateQueries({ queryKey: ['contracts', 'list'] })
  qc.invalidateQueries({ queryKey: ['contracts', record.id, 'timeline'] })
  qc.invalidateQueries({ queryKey: ['dashboard'] })
}

const patch = useMutation({
  mutationFn: (body) => contractsApi.update(props.id, body),
  onSuccess: (r) => {
    errors.value = {}
    setRecord(r)
  },
  onError: (err) => {
    errors.value = fieldErrors(err)
    toast.error(errorMessage(err))
  },
})
const save = (body) => patch.mutateAsync(body).catch(() => null)
function saveMoney(field, text) {
  const value = parseBRL(text)
  if (value === undefined) return toast.error('Valor inválido. Ex.: 1.500,00')
  save({ [field]: value })
}

// --- status
const cancelOpen = ref(false)
const cancelReason = ref('')
const setStatus = useMutation({
  mutationFn: ({ status, reason }) => contractsApi.setStatus(props.id, status, reason),
  onSuccess: (r) => {
    setRecord(r)
    toast.success(`Contrato ${CONTRACT_STATUS[r.status].label.toLowerCase()}`)
    if (r.status === 'active' && r.installments.length) tab.value = 'installments'
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function goTo(status) {
  if (status === 'canceled') {
    cancelReason.value = ''
    cancelOpen.value = true
    return
  }
  if (['signed', 'active', 'ended'].includes(status)) {
    const messages = {
      signed: 'Depois de assinado, o texto não pode mais ser editado.',
      active:
        'As parcelas são geradas automaticamente se ainda não existirem, e o contrato passa a contar no MRR.',
      ended: 'Parcelas futuras ainda não pagas serão canceladas.',
    }
    const ok = await confirm({
      title: `${CONTRACT_ACTION[status]}?`,
      message: messages[status],
      confirmLabel: CONTRACT_ACTION[status],
    })
    if (!ok) return
  }
  setStatus.mutate({ status })
}
const forward = computed(() =>
  (c.value?.allowed_status ?? []).filter((s) => !['canceled', 'draft'].includes(s)),
)
// Próximo passo "natural" de cada status (botão em destaque). "Em renovação" e
// "encerrado" acontecem sozinhos pelo job diário, então não ficam em destaque.
const NEXT = { draft: 'sent', sent: 'signed', signed: 'active', renewing: 'active' }

// --- documento
const editingDoc = ref(false)
const draftHtml = ref('')
const { data: variables } = useQuery({
  queryKey: ['contract-variables'],
  queryFn: contractVariablesApi,
  staleTime: Infinity,
  enabled: editingDoc,
})
const { data: clauses } = useQuery({
  queryKey: ['contract-clauses'],
  queryFn: () => clausesApi.list(),
  enabled: editingDoc,
})
function startEdit() {
  draftHtml.value = c.value.body_html
  editingDoc.value = true
}
async function saveDoc() {
  const r = await save({ body_html: draftHtml.value })
  if (r) {
    editingDoc.value = false
    toast.success(`Texto salvo (versão ${r.version})`)
  }
}
const rerender = useMutation({
  mutationFn: () => contractsApi.rerender(props.id),
  onSuccess: (r) => {
    setRecord(r)
    toast.success('Texto refeito a partir do template')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function askRerender() {
  const ok = await confirm({
    title: 'Refazer o texto pelo template?',
    message:
      'Usa os dados atuais do cliente e do contrato. Edições manuais no texto serão substituídas (a versão anterior fica no histórico).',
    confirmLabel: 'Refazer texto',
  })
  if (ok) rerender.mutate()
}

const versions = useQuery({
  queryKey: computed(() => ['contracts', props.id, 'versions']),
  queryFn: () => contractsApi.versions(props.id),
  enabled: computed(() => tab.value === 'versions'),
})
const viewing = ref(null)

const remove = useMutation({
  mutationFn: () => contractsApi.remove(props.id),
  onSuccess: () => {
    qc.invalidateQueries({ queryKey: ['contracts'] })
    toast.info('Contrato excluído')
    router.push('/contratos')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function askDelete() {
  const ok = await confirm({
    title: 'Excluir contrato?',
    message: `${c.value.number} será excluído. O número não é reaproveitado.`,
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate()
}

const TABS = computed(() => [
  ['document', 'Documento'],
  ['installments', `Parcelas (${c.value?.installments.length ?? 0})`],
  ['timeline', 'Histórico'],
  ['versions', 'Versões'],
])
</script>

<template>
  <div v-if="query.isPending.value" class="space-y-4">
    <SkeletonBlock class="h-12 w-1/2" />
    <SkeletonBlock class="h-80" />
  </div>
  <EmptyState
    v-else-if="query.isError.value"
    title="Contrato não encontrado"
    description="Ele pode ter sido excluído."
  />

  <div v-else-if="c">
    <header class="flex flex-wrap items-start gap-4">
      <div class="min-w-0 flex-1">
        <p class="text-xs tabular-nums text-muted">
          {{ c.number }} · {{ CONTRACT_TYPE[c.contract_type] }}
        </p>
        <h1 class="page-title">{{ c.title }}</h1>
        <div class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          <StatusBadge :tone="CONTRACT_STATUS[c.status].tone">{{
            CONTRACT_STATUS[c.status].label
          }}</StatusBadge>
          <span v-if="c.value" class="tabular-nums">{{ formatBRL(c.value) }}</span>
          <span v-if="c.monthly_value" class="tabular-nums">
            {{ formatBRL(c.monthly_value) }}<span class="text-xs text-muted">/mês</span>
          </span>
          <span v-if="c.end_date" class="text-muted">
            até {{ formatDate(c.end_date) }}
            <template
              v-if="
                c.days_to_end !== null &&
                c.days_to_end >= 0 &&
                ['active', 'renewing'].includes(c.status)
              "
            >
              ({{ c.days_to_end }} dia(s))
            </template>
          </span>
        </div>
        <p v-if="c.cancel_reason" class="mt-2 text-sm text-danger-fg">
          Motivo do cancelamento: {{ c.cancel_reason }}
        </p>
      </div>
      <div class="flex flex-wrap gap-2">
        <BaseButton
          v-for="s in forward"
          :key="s"
          size="sm"
          :variant="s === NEXT[c.status] ? 'primary' : 'secondary'"
          :loading="setStatus.isPending.value"
          @click="goTo(s)"
        >
          {{ CONTRACT_ACTION[s] }}
        </BaseButton>
        <a
          :href="contractsApi.pdfUrl(c.id)"
          class="inline-flex h-8 items-center gap-1.5 rounded-md border border-border px-3 text-[13px] text-fg hover:border-border-strong hover:bg-surface"
        >
          <Download class="size-4" aria-hidden="true" /> PDF
        </a>
        <BaseButton
          variant="secondary"
          size="sm"
          @click="
            ui.openCreate('task', { contact: c.contact, company: c.company, contract_id: c.id })
          "
        >
          <ListPlus class="size-4" aria-hidden="true" /> Tarefa
        </BaseButton>
        <BaseButton
          v-if="c.allowed_status.includes('canceled')"
          variant="ghost"
          size="sm"
          class="text-danger-fg"
          @click="goTo('canceled')"
        >
          Cancelar
        </BaseButton>
        <BaseButton
          v-if="['draft', 'canceled'].includes(c.status)"
          variant="ghost"
          size="icon"
          aria-label="Excluir contrato"
          @click="askDelete"
        >
          <Trash2 class="size-4" aria-hidden="true" />
        </BaseButton>
      </div>
    </header>

    <div class="mt-8 grid gap-8 xl:grid-cols-[340px_1fr]">
      <section aria-label="Dados do contrato" class="space-y-6">
        <div class="space-y-1 text-sm">
          <h2 class="mb-1 text-[13px] font-normal text-muted">Cliente</h2>
          <RouterLink
            v-if="c.company"
            :to="`/empresas/${c.company.id}`"
            class="flex items-center gap-2 rounded-md px-2 py-1 hover:bg-surface-muted"
          >
            <Building2 class="size-4 text-muted" aria-hidden="true" /> {{ c.company.name }}
          </RouterLink>
          <RouterLink
            v-if="c.contact"
            :to="`/contatos/${c.contact.id}`"
            class="flex items-center gap-2 rounded-md px-2 py-1 hover:bg-surface-muted"
          >
            <User class="size-4 text-muted" aria-hidden="true" /> {{ c.contact.name }}
          </RouterLink>
          <RouterLink
            v-if="c.opportunity"
            :to="`/pipeline/${c.opportunity.id}`"
            class="flex items-center gap-2 rounded-md px-2 py-1 hover:bg-surface-muted"
          >
            <SquareKanban class="size-4 text-muted" aria-hidden="true" /> {{ c.opportunity.title }}
          </RouterLink>
        </div>

        <div>
          <h2 class="mb-1 text-[13px] font-normal text-muted">Condições</h2>
          <InlineField label="Título" :value="c.title" @save="(v) => v && save({ title: v })" />
          <InlineField
            label="Tipo"
            type="select"
            :options="toOptions(CONTRACT_TYPE)"
            :value="c.contract_type"
            @save="(v) => v && save({ contract_type: v })"
          />
          <InlineField
            label="Valor total"
            :value="
              c.value ? Number(c.value).toLocaleString('pt-BR', { minimumFractionDigits: 2 }) : null
            "
            :display="c.value ? formatBRL(c.value) : null"
            @save="(v) => saveMoney('value', v)"
          />
          <InlineField
            v-if="c.value"
            label="Parcelas"
            type="number"
            :value="c.installments_count"
            @save="(v) => save({ installments_count: v ? Number(v) : null })"
          />
          <InlineField
            label="Valor mensal"
            :value="
              c.monthly_value
                ? Number(c.monthly_value).toLocaleString('pt-BR', { minimumFractionDigits: 2 })
                : null
            "
            :display="c.monthly_value ? formatBRL(c.monthly_value) : null"
            @save="(v) => saveMoney('monthly_value', v)"
          />
          <InlineField
            label="Pagamento"
            type="select"
            :options="toOptions(PAYMENT_METHOD)"
            :value="c.payment_method"
            @save="(v) => save({ payment_method: v })"
          />
          <InlineField
            label="Condições"
            :value="c.payment_terms"
            placeholder="Ex.: todo dia 10"
            @save="(v) => save({ payment_terms: v })"
          />
          <InlineField
            label="1º vencimento"
            type="date"
            :value="c.first_due_date"
            :display="formatDate(c.first_due_date)"
            @save="(v) => save({ first_due_date: v })"
          />
        </div>

        <div>
          <h2 class="mb-1 text-[13px] font-normal text-muted">Vigência</h2>
          <InlineField
            label="Início"
            type="date"
            :value="c.start_date"
            :display="formatDate(c.start_date)"
            :error="errors.start_date"
            @save="(v) => save({ start_date: v })"
          />
          <InlineField
            label="Fim"
            type="date"
            :value="c.end_date"
            :display="formatDate(c.end_date)"
            placeholder="Indeterminado"
            @save="(v) => save({ end_date: v })"
          />
          <InlineField
            label="Renovação automática"
            type="select"
            :options="[
              { value: 'sim', label: 'Sim' },
              { value: 'nao', label: 'Não' },
            ]"
            :value="c.auto_renew ? 'sim' : 'nao'"
            @save="(v) => save({ auto_renew: v === 'sim' })"
          />
          <InlineField
            v-if="c.auto_renew"
            label="Renova por (meses)"
            type="number"
            :value="c.renewal_months"
            @save="(v) => v && save({ renewal_months: Number(v) })"
          />
          <InlineField
            label="Reajuste"
            type="select"
            :options="toOptions(READJUSTMENT_INDEX)"
            :value="c.readjustment_index"
            @save="(v) => v && save({ readjustment_index: v })"
          />
          <InlineField
            v-if="c.readjustment_index !== 'none'"
            label="Próximo reajuste"
            type="date"
            :value="c.next_readjustment_date"
            :display="formatDate(c.next_readjustment_date)"
            @save="(v) => save({ next_readjustment_date: v })"
          />
        </div>

        <CustomFieldValues
          entity="contract"
          :values="c.custom_fields"
          :errors="errors"
          @save="(cf) => save({ custom_fields: cf })"
        />
        <InlineField
          label="Observações"
          type="textarea"
          :value="c.notes"
          @save="(v) => save({ notes: v })"
        />
        <p class="text-xs text-subtle">
          Criado {{ timeAgo(c.created_at) }}
          <template v-if="c.signed_at"> · assinado em {{ formatDateTime(c.signed_at) }}</template>
          <template v-if="c.owner"> · responsável {{ c.owner.name }}</template>
        </p>
      </section>

      <section aria-label="Documento e acompanhamento" class="min-w-0">
        <div class="mb-4 flex gap-4 overflow-x-auto border-b border-border" role="tablist">
          <button
            v-for="t in TABS"
            :key="t[0]"
            type="button"
            role="tab"
            :aria-selected="tab === t[0]"
            class="-mb-px whitespace-nowrap border-b-2 pb-2.5 text-sm transition-colors duration-fast"
            :class="tab === t[0] ? 'border-brand text-fg' : 'border-transparent text-muted'"
            @click="tab = t[0]"
          >
            {{ t[1] }}
          </button>
        </div>

        <div v-if="tab === 'document'">
          <div
            v-if="c.missing_variables && !editingDoc"
            class="mb-3 flex items-start gap-2 rounded-md border border-warning/30 bg-warning-soft px-3 py-2 text-[13px] text-warning-fg"
            role="status"
          >
            <AlertTriangle class="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            {{ c.missing_variables }} informação(ões) faltando no texto (destacadas). Complete os
            dados do cliente/contrato e use “Refazer pelo template”, ou edite o texto.
          </div>
          <div class="mb-3 flex flex-wrap items-center gap-2">
            <template v-if="editingDoc">
              <BaseButton size="sm" :loading="patch.isPending.value" @click="saveDoc"
                >Salvar texto</BaseButton
              >
              <BaseButton size="sm" variant="ghost" @click="editingDoc = false"
                >Cancelar</BaseButton
              >
              <span class="text-xs text-muted">Cada salvamento gera uma versão nova.</span>
            </template>
            <template v-else-if="editable">
              <BaseButton size="sm" variant="secondary" @click="startEdit">
                <Pencil class="size-3.5" aria-hidden="true" /> Editar texto
              </BaseButton>
              <BaseButton
                v-if="c.template_id"
                size="sm"
                variant="ghost"
                :loading="rerender.isPending.value"
                @click="askRerender"
              >
                <RefreshCw class="size-3.5" aria-hidden="true" /> Refazer pelo template
              </BaseButton>
            </template>
            <span v-else class="text-xs text-muted"
              >Texto travado após a assinatura (versão {{ c.version }}).</span
            >
          </div>
          <RichTextEditor
            v-if="editingDoc"
            v-model="draftHtml"
            :variables="variables ?? []"
            :clauses="clauses ?? []"
          />
          <!-- O HTML já vem sanitizado pela API (tags permitidas, sem scripts). -->
          <!-- eslint-disable vue/no-v-html -->
          <article
            v-else-if="c.body_html"
            class="contract-doc card px-6 py-8 sm:px-12"
            v-html="c.body_html"
          />
          <!-- eslint-enable vue/no-v-html -->
          <EmptyState
            v-else
            :icon="FileText"
            title="Contrato sem texto"
            description="Escreva o texto ou crie o contrato a partir de um template."
          >
            <BaseButton v-if="editable" size="sm" variant="secondary" @click="startEdit"
              >Escrever texto</BaseButton
            >
          </EmptyState>
        </div>

        <InstallmentsTable v-else-if="tab === 'installments'" :contract="c" />
        <TimelineFeed v-else-if="tab === 'timeline'" :contract-id="c.id" />
        <ul v-else class="card divide-y divide-border">
          <li
            v-for="v in versions.data.value ?? []"
            :key="v.id"
            class="flex items-center gap-3 px-4 py-3 text-sm"
          >
            <History class="size-4 text-muted" aria-hidden="true" />
            <span class="flex-1">Versão {{ v.version }}</span>
            <span class="text-xs text-muted">{{ formatDateTime(v.created_at) }}</span>
            <BaseButton size="sm" variant="ghost" @click="viewing = v">Ver</BaseButton>
          </li>
        </ul>
      </section>
    </div>

    <BaseDialog
      :open="Boolean(viewing)"
      :title="`Versão ${viewing?.version}`"
      width="max-w-3xl"
      @close="viewing = null"
    >
      <!-- eslint-disable-next-line vue/no-v-html -->
      <article class="contract-doc max-h-[65vh] overflow-y-auto" v-html="viewing?.body_html" />
    </BaseDialog>

    <BaseDialog
      :open="cancelOpen"
      title="Cancelar contrato"
      width="max-w-md"
      @close="cancelOpen = false"
    >
      <form
        @submit.prevent="
          cancelReason.trim() &&
          (setStatus.mutate({ status: 'canceled', reason: cancelReason.trim() }),
          (cancelOpen = false))
        "
      >
        <p class="mb-3 text-sm text-muted">
          Parcelas pendentes serão canceladas. Informe o motivo:
        </p>
        <input
          v-model="cancelReason"
          type="text"
          maxlength="300"
          aria-label="Motivo do cancelamento"
          class="h-10 w-full rounded-md border border-border px-3 text-sm font-light focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
        />
        <div class="mt-5 flex justify-end gap-2">
          <BaseButton variant="secondary" @click="cancelOpen = false">Voltar</BaseButton>
          <BaseButton type="submit" variant="danger" :disabled="!cancelReason.trim()"
            >Cancelar contrato</BaseButton
          >
        </div>
      </form>
    </BaseDialog>
  </div>
</template>
