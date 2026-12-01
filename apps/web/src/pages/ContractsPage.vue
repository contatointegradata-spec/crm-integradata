<script setup>
import { refDebounced } from '@vueuse/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { BellRing, Download, FileSignature, Plus, Search } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import DataTable from '@/components/ui/DataTable.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useToast } from '@/composables/useToast'
import RevenueChart from '@/features/contracts/RevenueChart.vue'
import { contractsApi, dashboardApi } from '@/lib/crm'
import {
  CONTRACT_STATUS,
  CONTRACT_TYPE,
  errorMessage,
  formatBRL,
  formatDate,
  toOptions,
} from '@/lib/format'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const auth = useAuthStore()
const toast = useToast()
const qc = useQueryClient()
const route = useRoute()
const router = useRouter()

const { data: dash, isPending: dashPending } = useQuery({
  queryKey: ['dashboard'],
  queryFn: dashboardApi,
})

const search = ref('')
const q = refDebounced(search, 250)
const status = ref(route.query.status ? [].concat(route.query.status) : [])
const type = ref(null)
const expiring = ref(route.query.vencendo === '1')
const sort = ref('-created_at')

const params = computed(() => ({
  q: q.value,
  status: status.value,
  contract_type: type.value,
  expiring_days: expiring.value ? 30 : null,
  sort: sort.value,
}))
const list = useQuery({
  queryKey: computed(() => ['contracts', 'list', params.value]),
  queryFn: () => contractsApi.list(params.value),
})
const rows = computed(() => (list.data.value ?? []).map((c) => ({ ...c, name: c.number })))

function toggleStatus(s) {
  status.value = status.value.includes(s)
    ? status.value.filter((x) => x !== s)
    : [...status.value, s]
}

const metrics = computed(() =>
  dash.value
    ? [
        {
          label: 'MRR',
          value: formatBRL(dash.value.mrr),
          hint: `ARR ${formatBRL(dash.value.arr)}`,
        },
        {
          label: 'Contratos ativos',
          value: dash.value.active_contracts,
          hint: `${dash.value.expiring_30d} vencem em 30 dias`,
          onClick: () => (expiring.value = true),
        },
        {
          label: 'A receber no mês',
          value: formatBRL(dash.value.due_this_month),
          hint: `recebido ${formatBRL(dash.value.received_this_month)}`,
        },
        {
          label: 'Parcelas atrasadas',
          value: dash.value.overdue_installments,
          hint: formatBRL(dash.value.overdue_amount),
          alert: dash.value.overdue_installments > 0,
        },
      ]
    : [],
)

const columns = [
  { key: 'number', label: 'Contrato', sortKey: 'number' },
  { key: 'client', label: 'Cliente' },
  { key: 'status', label: 'Status' },
  { key: 'amount', label: 'Valor', class: 'text-right' },
  { key: 'end_date', label: 'Vigência até', sortKey: 'end_date' },
]
const selected = ref([])

const runAlerts = useMutation({
  mutationFn: contractsApi.runAlerts,
  onSuccess: (r) => {
    qc.invalidateQueries({ queryKey: ['contracts'] })
    qc.invalidateQueries({ queryKey: ['tasks'] })
    qc.invalidateQueries({ queryKey: ['today'] })
    toast.success(
      `Alertas verificados: ${r.tasks_created} tarefa(s) nova(s), ${r.renewed} renovado(s), ${r.ended} encerrado(s).`,
    )
  },
  onError: (err) => toast.error(errorMessage(err)),
})

function exportCsv() {
  const { sort: _s, ...p } = params.value
  window.location.href = contractsApi.exportUrl(p)
}
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Contratos</h1>
        <p class="mt-1 text-sm text-muted">Vigência, renovação, parcelas e receita recorrente.</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <BaseButton
          v-if="auth.user?.role === 'admin'"
          variant="ghost"
          size="sm"
          :loading="runAlerts.isPending.value"
          title="Roda agora a verificação diária de vencimentos e reajustes"
          @click="runAlerts.mutate()"
        >
          <BellRing class="size-4" aria-hidden="true" /> Verificar alertas
        </BaseButton>
        <BaseButton variant="secondary" size="sm" @click="exportCsv">
          <Download class="size-4" aria-hidden="true" /> Exportar
        </BaseButton>
        <BaseButton size="sm" @click="ui.openCreate('contract')">
          <Plus class="size-4" aria-hidden="true" /> Novo contrato
        </BaseButton>
      </div>
    </header>

    <section aria-label="Resumo financeiro" class="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <template v-if="dashPending">
        <SkeletonBlock v-for="i in 4" :key="i" class="h-28" />
      </template>
      <component
        :is="m.onClick ? 'button' : 'div'"
        v-for="m in metrics"
        v-else
        :key="m.label"
        type="button"
        class="card p-4 text-left sm:p-5"
        :class="m.onClick ? 'transition-colors duration-fast hover:border-border-strong' : ''"
        @click="m.onClick?.()"
      >
        <p class="text-[13px] text-muted">{{ m.label }}</p>
        <p
          class="metric mt-3 !text-[22px] sm:!text-[28px]"
          :class="m.alert ? 'text-danger-fg' : ''"
        >
          {{ m.value }}
        </p>
        <p class="mt-1.5 text-xs text-muted">{{ m.hint }}</p>
      </component>
    </section>

    <section v-if="dash" class="card mt-6 p-5" aria-labelledby="revenue-title">
      <h2 id="revenue-title" class="mb-4 text-[15px]">Receita prevista × recebida</h2>
      <RevenueChart :months="dash.revenue_by_month" />
    </section>

    <div class="mb-4 mt-8 flex flex-wrap items-center gap-2">
      <label class="relative min-w-[220px] flex-1 sm:max-w-xs">
        <span class="sr-only">Buscar contratos</span>
        <Search
          class="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle"
          aria-hidden="true"
        />
        <input
          v-model="search"
          type="search"
          placeholder="Número, cliente, CNPJ…"
          class="h-9 w-full rounded-md border border-border bg-bg pl-9 pr-3 text-sm font-light placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
        />
      </label>
      <div class="flex flex-wrap gap-1" role="group" aria-label="Filtrar por status">
        <button
          v-for="(s, key) in CONTRACT_STATUS"
          :key="key"
          type="button"
          :aria-pressed="status.includes(key)"
          class="h-8 rounded-full border px-3 text-[13px] transition-colors duration-fast"
          :class="
            status.includes(key)
              ? 'border-brand bg-brand-soft text-brand-fg'
              : 'border-border text-muted hover:text-fg'
          "
          @click="toggleStatus(key)"
        >
          {{ s.label }}
        </button>
      </div>
      <BaseSelect
        v-model="type"
        size="sm"
        class="w-40"
        placeholder="Todos os tipos"
        aria-label="Tipo"
        :options="toOptions(CONTRACT_TYPE)"
      />
      <button
        type="button"
        :aria-pressed="expiring"
        class="h-8 rounded-full border px-3 text-[13px]"
        :class="
          expiring
            ? 'border-warning bg-warning-soft text-warning-fg'
            : 'border-border text-muted hover:text-fg'
        "
        @click="expiring = !expiring"
      >
        Vencem em 30 dias
      </button>
    </div>

    <DataTable
      v-model:selected="selected"
      v-model:sort="sort"
      :rows="rows"
      :columns="columns"
      :loading="list.isPending.value"
      aria-label="Lista de contratos"
      @row-click="(c) => router.push(`/contratos/${c.id}`)"
    >
      <template #cell-number="{ row }">
        <p class="font-normal tabular-nums text-fg">{{ row.number }}</p>
        <p class="max-w-[280px] truncate text-xs text-muted">{{ row.title }}</p>
      </template>
      <template #cell-client="{ row }">
        <span class="text-muted">{{ row.company?.name ?? row.contact?.name ?? '' }}</span>
      </template>
      <template #cell-status="{ row }">
        <StatusBadge :tone="CONTRACT_STATUS[row.status].tone">{{
          CONTRACT_STATUS[row.status].label
        }}</StatusBadge>
      </template>
      <template #cell-amount="{ row }">
        <span class="whitespace-nowrap tabular-nums">
          <template v-if="row.value">{{ formatBRL(row.value) }}</template>
          <template v-if="row.value && row.monthly_value"> + </template>
          <template v-if="row.monthly_value"
            >{{ formatBRL(row.monthly_value)
            }}<span class="text-xs text-muted">/mês</span></template
          >
        </span>
      </template>
      <template #cell-end_date="{ row }">
        <span
          class="whitespace-nowrap"
          :class="
            row.days_to_end !== null &&
            row.days_to_end <= 30 &&
            ['active', 'renewing'].includes(row.status)
              ? 'text-warning-fg'
              : 'text-muted'
          "
        >
          {{ row.end_date ? formatDate(row.end_date) : 'Indeterminado' }}
          <template
            v-if="
              row.days_to_end !== null &&
              row.days_to_end >= 0 &&
              ['active', 'renewing'].includes(row.status)
            "
          >
            · {{ row.days_to_end }}d
          </template>
        </span>
      </template>
      <template #empty>
        <EmptyState
          :icon="FileSignature"
          title="Nenhum contrato"
          description="Crie a partir de uma oportunidade ganha ou pelo botão “Novo contrato”."
        >
          <BaseButton size="sm" @click="ui.openCreate('contract')">
            <Plus class="size-4" aria-hidden="true" /> Novo contrato
          </BaseButton>
        </EmptyState>
      </template>
    </DataTable>
  </div>
</template>
