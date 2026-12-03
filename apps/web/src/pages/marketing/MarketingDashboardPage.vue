<script setup>
/**
 * Painel de marketing: o que a Meta mede (investimento, alcance, cliques, leads) ao lado do que
 * o CRM sabe (leads que viraram oportunidade e venda) → CPL, CAC e ROAS reais por campanha.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { FileDown, Megaphone, RefreshCw } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import ColumnChart from '@/components/ui/ColumnChart.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useToast } from '@/composables/useToast'
import { deliveryOf, fmtInt, fmtPct, fmtRoas, OBJECTIVES } from '@/features/marketing/constants'
import { useMarketingAccounts } from '@/composables/useMarketingAccounts'
import { marketingApi } from '@/lib/crm'
import { errorMessage, formatBRL, formatDateTime, toDateOnly } from '@/lib/format'

const toast = useToast()
const qc = useQueryClient()
const PERIODS = [
  { value: '7', label: 'Últimos 7 dias' },
  { value: '14', label: 'Últimos 14 dias' },
  { value: '30', label: 'Últimos 30 dias' },
  { value: '90', label: 'Últimos 90 dias' },
]
const period = ref('30')
const params = computed(() => {
  const to = new Date()
  const from = new Date(to)
  from.setDate(from.getDate() - Number(period.value) + 1)
  return { date_from: toDateOnly(from), date_to: toDateOnly(to) }
})

const conn = useQuery({ queryKey: ['marketing', 'connection'], queryFn: marketingApi.connection })
const summary = useQuery({
  queryKey: computed(() => ['marketing', 'summary', params.value]),
  queryFn: () => marketingApi.summary(params.value),
  enabled: () => !!conn.data.value?.connected,
})
const s = computed(() => summary.data.value)
const hasData = computed(() => (s.value?.campaigns ?? []).length > 0)

const sync = useMutation({
  mutationFn: () => marketingApi.sync(Number(period.value) > 30 ? 90 : 30),
  onSuccess: () => {
    qc.invalidateQueries({ queryKey: ['marketing'] })
    toast.success('Dados da Meta atualizados')
  },
  onError: (err) => toast.error(errorMessage(err)),
})

const kpis = computed(() => {
  const t = s.value?.totals
  if (!t) return []
  return [
    { label: 'Investimento', value: formatBRL(t.spend) },
    { label: 'Alcance', value: fmtInt(t.reach) },
    { label: 'Impressões', value: fmtInt(t.impressions) },
    { label: 'Cliques no link', value: fmtInt(t.link_clicks) },
    { label: 'CTR', value: fmtPct(t.ctr) },
    { label: 'CPC', value: t.cpc ? formatBRL(t.cpc) : '—' },
    { label: 'Leads (Meta)', value: fmtInt(t.leads) },
    { label: 'Custo por lead', value: t.cost_per_lead ? formatBRL(t.cost_per_lead) : '—' },
  ]
})
const crmKpis = computed(() => {
  const c = s.value?.crm
  if (!c) return []
  return [
    { label: 'Leads no CRM', value: fmtInt(c.leads), hint: 'Capturas vindas da Meta' },
    { label: 'Oportunidades', value: fmtInt(c.opportunities) },
    { label: 'Vendas', value: fmtInt(c.won) },
    { label: 'Receita', value: formatBRL(c.revenue) },
    {
      label: 'CPL real',
      value: c.cpl ? formatBRL(c.cpl) : '—',
      hint: 'Investimento ÷ leads no CRM',
    },
    { label: 'CAC', value: c.cac ? formatBRL(c.cac) : '—', hint: 'Investimento ÷ vendas' },
    { label: 'ROAS', value: fmtRoas(c.roas), hint: 'Receita ÷ investimento' },
  ]
})
const dayLabel = (iso) => {
  const [, m, d] = iso.split('-')
  return `${d}/${m}`
}
// Conta escolhida no topo (Integradata ou cliente de tráfego)
const { isHouse, current: currentAccount, connectRoute } = useMarketingAccounts()
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">
          Marketing<span v-if="!isHouse" class="text-muted"> · {{ currentAccount.name }}</span>
        </h1>
        <p class="mt-1 text-sm text-muted">
          <template v-if="isHouse">
            Anúncios da Meta (Facebook e Instagram) e o que eles geraram de verdade no CRM.
          </template>
          <template v-else>Números da Meta da conta deste cliente de tráfego.</template>
        </p>
      </div>
      <div v-if="conn.data.value?.connected" class="flex items-end gap-2">
        <BaseSelect v-model="period" aria-label="Período" :options="PERIODS" />
        <a
          v-if="!isHouse && currentAccount.id"
          :href="marketingApi.reportPdfUrl(currentAccount.id, params)"
          class="inline-flex h-9 items-center gap-2 rounded-md border border-border px-3 text-sm hover:bg-surface-muted"
        >
          <FileDown class="size-4" aria-hidden="true" /> Relatório PDF
        </a>
        <BaseButton variant="secondary" :loading="sync.isPending.value" @click="sync.mutate()">
          <RefreshCw class="size-4" aria-hidden="true" />
          Sincronizar
        </BaseButton>
      </div>
    </header>

    <div v-if="conn.isPending.value" class="grid gap-3 md:grid-cols-4">
      <SkeletonBlock v-for="i in 4" :key="i" class="h-24" />
    </div>

    <div v-else-if="!conn.data.value?.connected" class="card">
      <EmptyState
        :icon="Megaphone"
        title="Conecte a Meta para começar"
        description="Com a conta de anúncios conectada, o CRM mostra investimento, resultados e o retorno real de cada campanha — e cria campanhas sem abrir o Gerenciador de Anúncios."
      >
        <RouterLink
          :to="connectRoute"
          class="inline-flex h-9 items-center rounded-md bg-brand px-4 text-sm text-white transition-colors duration-fast hover:bg-brand-hover"
        >
          Conectar a Meta
        </RouterLink>
      </EmptyState>
    </div>

    <template v-else>
      <p
        v-if="conn.data.value.last_error"
        class="mb-4 rounded-md bg-danger-soft px-3 py-2 text-sm text-danger-fg"
        role="alert"
      >
        {{ conn.data.value.last_error }}
      </p>
      <p class="mb-4 text-xs text-muted">
        {{ conn.data.value.ad_account_name ?? 'Sem conta de anúncios' }}
        <template v-if="conn.data.value.last_sync_at">
          · atualizado em {{ formatDateTime(conn.data.value.last_sync_at) }}
        </template>
      </p>

      <div v-if="summary.isPending.value" class="grid gap-3 md:grid-cols-4">
        <SkeletonBlock v-for="i in 8" :key="i" class="h-20" />
      </div>
      <div v-else-if="!hasData" class="card">
        <EmptyState
          :icon="Megaphone"
          title="Sem dados no período"
          description="Clique em Sincronizar para buscar campanhas e métricas da Meta."
        />
      </div>
      <template v-else-if="s">
        <section aria-labelledby="meta-kpis" class="mb-6">
          <h2 id="meta-kpis" class="mb-2 text-[13px] text-muted">Na Meta</h2>
          <dl class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div v-for="k in kpis" :key="k.label" class="card p-4">
              <dt class="text-xs text-muted">{{ k.label }}</dt>
              <dd class="mt-1 text-xl font-light tabular-nums">{{ k.value }}</dd>
            </div>
          </dl>
        </section>

        <section v-if="isHouse" aria-labelledby="crm-kpis" class="mb-8">
          <h2 id="crm-kpis" class="mb-2 text-[13px] text-muted">No CRM (resultado real)</h2>
          <dl class="grid gap-3 sm:grid-cols-2 lg:grid-cols-7">
            <div v-for="k in crmKpis" :key="k.label" class="card p-4" :title="k.hint">
              <dt class="text-xs text-muted">{{ k.label }}</dt>
              <dd class="mt-1 text-xl font-light tabular-nums">{{ k.value }}</dd>
            </div>
          </dl>
        </section>

        <section aria-labelledby="spend-title" class="card mb-6 p-4">
          <h2 id="spend-title" class="mb-3 text-[15px] font-normal">Investimento por dia</h2>
          <ColumnChart
            :categories="s.days.map((d) => ({ key: d.day, label: dayLabel(d.day) }))"
            :series="[{ name: 'Investimento', values: s.days.map((d) => Number(d.spend)) }]"
            :format="(v) => formatBRL(v)"
            :format-axis="(v) => formatBRL(v, { compact: true })"
            aria-label="Investimento diário na Meta"
          />
        </section>

        <section aria-labelledby="campaigns-title" class="card overflow-x-auto p-4">
          <div class="mb-3 flex items-center justify-between gap-3">
            <h2 id="campaigns-title" class="text-[15px] font-normal">Campanhas</h2>
            <RouterLink
              :to="{ name: 'marketing-campaigns' }"
              class="text-sm text-brand-fg underline-offset-2 hover:underline"
            >
              Gerenciar campanhas
            </RouterLink>
          </div>
          <table class="w-full min-w-[900px] text-sm">
            <thead class="text-left text-xs text-muted">
              <tr>
                <th class="py-2 font-normal">Campanha</th>
                <th class="py-2 text-right font-normal">Investido</th>
                <th class="py-2 text-right font-normal">Impressões</th>
                <th class="py-2 text-right font-normal">CTR</th>
                <th class="py-2 text-right font-normal">Leads Meta</th>
                <th v-if="!isHouse" class="py-2 text-right font-normal">Conversas</th>
                <th v-if="isHouse" class="py-2 text-right font-normal">Leads CRM</th>
                <th v-if="isHouse" class="py-2 text-right font-normal">Vendas</th>
                <th v-if="isHouse" class="py-2 text-right font-normal">Receita</th>
                <th v-if="isHouse" class="py-2 text-right font-normal">ROAS</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-for="c in s.campaigns" :key="c.external_id">
                <td class="py-2.5 pr-3">
                  <p class="flex items-center gap-2">
                    {{ c.name }}
                    <StatusBadge v-if="c.status" :tone="deliveryOf(c.status).tone">
                      {{ deliveryOf(c.status).label }}
                    </StatusBadge>
                  </p>
                  <p class="text-xs text-muted">{{ OBJECTIVES[c.objective] ?? c.objective }}</p>
                </td>
                <td class="py-2.5 text-right tabular-nums">{{ formatBRL(c.spend) }}</td>
                <td class="py-2.5 text-right tabular-nums">{{ fmtInt(c.impressions) }}</td>
                <td class="py-2.5 text-right tabular-nums">{{ fmtPct(c.ctr) }}</td>
                <td class="py-2.5 text-right tabular-nums">{{ fmtInt(c.leads) }}</td>
                <td v-if="!isHouse" class="py-2.5 text-right tabular-nums">
                  {{ fmtInt(c.messages) }}
                </td>
                <td v-if="isHouse" class="py-2.5 text-right tabular-nums">
                  {{ fmtInt(c.crm.leads) }}
                </td>
                <td v-if="isHouse" class="py-2.5 text-right tabular-nums">
                  {{ fmtInt(c.crm.won) }}
                </td>
                <td v-if="isHouse" class="py-2.5 text-right tabular-nums">
                  {{ formatBRL(c.crm.revenue) }}
                </td>
                <td v-if="isHouse" class="py-2.5 text-right tabular-nums">
                  {{ fmtRoas(c.crm.roas) }}
                </td>
              </tr>
            </tbody>
          </table>
          <p class="mt-3 text-xs text-muted">
            Leads CRM: capturas com <code>utm_id</code> da campanha (a Meta preenche com
            <code v-pre>{{ campaign.id }}</code> nos parâmetros de URL) ou vindas do Lead Ads.
          </p>
        </section>
      </template>
    </template>
  </div>
</template>
