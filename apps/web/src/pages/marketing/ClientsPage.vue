<script setup>
/**
 * Clientes de tráfego: uma linha por conta de marketing (Integradata + clientes que você
 * gerencia), com investimento, resultados, alertas e quanto o cliente paga de gestão.
 *
 * Só vira conta quem você adicionar aqui (ou em "Gerenciar marketing" na empresa).
 * Cada cliente tem a própria conexão com a Meta; o seletor do topo troca a conta das telas.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import {
  Archive,
  Briefcase,
  CircleAlert,
  Download,
  FileDown,
  Link2,
  Plug,
  Plus,
  Users,
} from 'lucide-vue-next'
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import EntitySelect from '@/components/ui/EntitySelect.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import SlideOver from '@/components/ui/SlideOver.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useMarketingAccounts } from '@/composables/useMarketingAccounts'
import { useToast } from '@/composables/useToast'
import { fmtInt } from '@/features/marketing/constants'
import MetaSettings from '@/features/marketing/MetaSettings.vue'
import { downloadCsv } from '@/lib/csv'
import { marketingApi } from '@/lib/crm'
import { errorMessage, formatBRL, formatDateTime, toDateOnly } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const PERIODS = [
  { value: '7', label: 'Últimos 7 dias' },
  { value: '30', label: 'Últimos 30 dias' },
  { value: '90', label: 'Últimos 90 dias' },
]

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')
const marketing = useMarketingAccounts()
const onError = (err) => toast.error(errorMessage(err))

const period = ref('30')
const params = computed(() => {
  const to = new Date()
  const from = new Date(to)
  from.setDate(from.getDate() - Number(period.value) + 1)
  return { date_from: toDateOnly(from), date_to: toDateOnly(to) }
})
const list = useQuery({
  queryKey: computed(() => ['marketing-accounts', 'overview', params.value]),
  queryFn: () => marketingApi.accounts(params.value),
})
const rows = computed(() => list.data.value ?? [])
const clients = computed(() => rows.value.filter((a) => !a.is_house))
const refresh = () => qc.invalidateQueries({ queryKey: ['marketing-accounts'] })

// Visão de agência: soma só dos clientes (a Integradata fica de fora).
const totals = computed(() => {
  const sum = (key) => clients.value.reduce((acc, a) => acc + Number(a[key] ?? 0), 0)
  return [
    { label: 'Clientes ativos', value: fmtInt(clients.value.length) },
    { label: 'Investimento gerenciado', value: formatBRL(sum('spend')) },
    { label: 'Leads + conversas', value: fmtInt(sum('leads') + sum('messages')) },
    { label: 'Gestão (contratos/mês)', value: formatBRL(sum('monthly_fee')) },
  ]
})

function open(account) {
  marketing.select(account.id)
  router.push({ name: 'marketing-dashboard' })
}

// --- Novo cliente ---
const creating = ref(false)
const form = reactive({ company: null, name: '' })
const create = useMutation({
  mutationFn: () =>
    marketingApi.createAccount({
      company_id: form.company?.id ?? null,
      name: form.name.trim() || null,
    }),
  onSuccess: (account) => {
    creating.value = false
    Object.assign(form, { company: null, name: '' })
    refresh()
    toast.success('Cliente adicionado. Agora conecte a Meta dele.')
    connecting.value = account
  },
  onError,
})

// --- Conectar a Meta do cliente ---
const connecting = ref(null)
watch(
  () => [route.query.conectar, rows.value.length],
  ([id]) => {
    const found = id && rows.value.find((a) => a.id === id)
    if (found) connecting.value = found
  },
  { immediate: true },
)
function closeConnect() {
  connecting.value = null
  if (route.query.conectar) router.replace({ query: {} })
  refresh()
}

// --- Link do relatório ---
const sharing = ref(null)
const link = useQuery({
  queryKey: computed(() => ['marketing-accounts', 'link', sharing.value?.id]),
  queryFn: () => marketingApi.reportLink(sharing.value.id),
  enabled: () => !!sharing.value?.report_link,
  retry: false,
})
const newLink = useMutation({
  mutationFn: () => marketingApi.createReportLink(sharing.value.id),
  onSuccess: (data) => {
    qc.setQueryData(['marketing-accounts', 'link', sharing.value.id], data)
    sharing.value = { ...sharing.value, report_link: true }
    refresh()
  },
  onError,
})
async function revokeLink() {
  const ok = await confirm({
    title: 'Desativar o link?',
    message: 'Quem tiver o link antigo deixa de ver o relatório.',
    confirmLabel: 'Desativar',
    danger: true,
  })
  if (!ok) return
  try {
    await marketingApi.revokeReportLink(sharing.value.id)
    sharing.value = { ...sharing.value, report_link: false }
    refresh()
  } catch (err) {
    onError(err)
  }
}

// --- Leads do Lead Ads do cliente ---
const leadsOf = ref(null)
const leads = useQuery({
  queryKey: computed(() => ['marketing-accounts', 'leads', leadsOf.value?.id]),
  queryFn: () => marketingApi.clientLeads(leadsOf.value.id),
  enabled: () => !!leadsOf.value,
})
function exportLeads() {
  downloadCsv(`leads-${leadsOf.value.name}.csv`, [
    ['Data', 'Nome', 'Telefone', 'E-mail', 'Cidade', 'Campanha', 'Respostas'],
    ...(leads.data.value ?? []).map((l) => [
      formatDateTime(l.created_at),
      l.name,
      l.phone,
      l.email,
      l.city,
      l.utm_campaign,
      l.message,
    ]),
  ])
}

async function archive(account) {
  const ok = await confirm({
    title: `Arquivar ${account.name}?`,
    message:
      'Some do seletor e para de sincronizar. Campanhas na Meta não mudam. Dá para voltar adicionando a empresa de novo.',
    confirmLabel: 'Arquivar',
  })
  if (!ok) return
  try {
    await marketingApi.updateAccount(account.id, { archived: true })
    if (marketing.current.value.id === account.id) marketing.select(null)
    refresh()
  } catch (err) {
    onError(err)
  }
}
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Clientes de tráfego</h1>
        <p class="mt-1 max-w-2xl text-sm text-muted">
          As contas de anúncio que você gerencia, lado a lado. Só entra aqui quem você adicionar:
          seus clientes do CRM continuam normais em Empresas.
        </p>
      </div>
      <div class="flex items-end gap-2">
        <BaseSelect v-model="period" aria-label="Período" :options="PERIODS" />
        <BaseButton v-if="isAdmin" @click="creating = true">
          <Plus class="size-4" aria-hidden="true" /> Novo cliente
        </BaseButton>
      </div>
    </header>

    <div v-if="list.isPending.value" class="space-y-3">
      <SkeletonBlock class="h-20" />
      <SkeletonBlock class="h-48" />
    </div>

    <template v-else>
      <section
        aria-label="Resumo dos clientes"
        class="mb-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
      >
        <div v-for="k in totals" :key="k.label" class="card p-4">
          <p class="text-xs text-muted">{{ k.label }}</p>
          <p class="mt-1 text-xl tabular-nums">{{ k.value }}</p>
        </div>
      </section>

      <div v-if="!clients.length" class="card mb-6">
        <EmptyState
          :icon="Briefcase"
          title="Nenhum cliente de tráfego ainda"
          description="Quando fechar gestão de tráfego com alguém, adicione aqui (ou em Empresas › Gerenciar marketing) e conecte a conta de anúncios dele."
        >
          <BaseButton v-if="isAdmin" @click="creating = true">
            <Plus class="size-4" aria-hidden="true" /> Adicionar cliente
          </BaseButton>
        </EmptyState>
      </div>

      <div class="card overflow-x-auto">
        <table class="w-full min-w-[920px] text-sm">
          <thead class="text-left text-xs text-muted">
            <tr class="border-b border-border">
              <th class="px-4 py-2.5 font-normal">Conta</th>
              <th class="px-2 py-2.5 font-normal">Situação</th>
              <th class="px-2 py-2.5 text-right font-normal">Investido</th>
              <th class="px-2 py-2.5 text-right font-normal">Leads</th>
              <th class="px-2 py-2.5 text-right font-normal">Custo/lead</th>
              <th class="px-2 py-2.5 text-right font-normal">Conversas</th>
              <th class="px-2 py-2.5 text-right font-normal">Ativas</th>
              <th class="px-2 py-2.5 text-right font-normal">Gestão/mês</th>
              <th class="px-4 py-2.5 text-right font-normal">Ações</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-for="a in rows" :key="a.id">
              <td class="px-4 py-3">
                <button type="button" class="text-left hover:text-brand" @click="open(a)">
                  {{ a.name }}
                </button>
                <span v-if="a.is_house" class="ml-1 text-xs text-subtle">sua empresa</span>
                <span class="block text-xs text-muted">
                  {{
                    [a.ad_account_name, a.ig_username && `@${a.ig_username}`]
                      .filter(Boolean)
                      .join(' · ') || 'Sem conta de anúncios'
                  }}
                  <RouterLink
                    v-if="a.company_id"
                    :to="{ name: 'company', params: { id: a.company_id } }"
                    class="ml-1 hover:text-brand"
                    >ver empresa</RouterLink
                  >
                </span>
              </td>
              <td class="px-2 py-3">
                <StatusBadge v-if="!a.alerts.length" tone="success">Ok</StatusBadge>
                <span
                  v-for="al in a.alerts"
                  :key="al.code"
                  class="flex items-center gap-1 text-xs text-warning-fg"
                  :title="al.message"
                >
                  <CircleAlert class="size-3.5 shrink-0" aria-hidden="true" />
                  <span class="max-w-[12rem] truncate">{{ al.message }}</span>
                </span>
              </td>
              <td class="whitespace-nowrap px-2 py-3 text-right tabular-nums">
                {{ formatBRL(a.spend) }}
              </td>
              <td class="whitespace-nowrap px-2 py-3 text-right tabular-nums">
                {{ fmtInt(a.leads) }}
              </td>
              <td class="whitespace-nowrap px-2 py-3 text-right tabular-nums">
                {{ a.cost_per_lead ? formatBRL(a.cost_per_lead) : '—' }}
              </td>
              <td class="whitespace-nowrap px-2 py-3 text-right tabular-nums">
                {{ fmtInt(a.messages) }}
              </td>
              <td class="whitespace-nowrap px-2 py-3 text-right tabular-nums">
                {{ fmtInt(a.active_campaigns) }}
              </td>
              <td class="whitespace-nowrap px-2 py-3 text-right tabular-nums">
                {{ a.monthly_fee !== null ? formatBRL(a.monthly_fee) : '—' }}
              </td>
              <td class="px-4 py-3">
                <div class="flex justify-end gap-1">
                  <template v-if="!a.is_house">
                    <BaseButton
                      v-if="isAdmin"
                      size="sm"
                      variant="ghost"
                      :aria-label="`Conectar a Meta de ${a.name}`"
                      title="Conexão com a Meta"
                      @click="connecting = a"
                    >
                      <Plug class="size-4" aria-hidden="true" />
                    </BaseButton>
                    <a
                      :href="marketingApi.reportPdfUrl(a.id, params)"
                      class="inline-flex size-8 items-center justify-center rounded-md text-muted hover:bg-surface-muted hover:text-fg"
                      :aria-label="`Relatório em PDF de ${a.name}`"
                      title="Relatório em PDF"
                    >
                      <FileDown class="size-4" aria-hidden="true" />
                    </a>
                    <BaseButton
                      size="sm"
                      variant="ghost"
                      :aria-label="`Link do relatório de ${a.name}`"
                      title="Link só leitura para o cliente"
                      @click="sharing = a"
                    >
                      <Link2 class="size-4" aria-hidden="true" />
                    </BaseButton>
                    <BaseButton
                      size="sm"
                      variant="ghost"
                      :aria-label="`Leads de ${a.name}`"
                      title="Leads do formulário (Lead Ads)"
                      @click="leadsOf = a"
                    >
                      <Users class="size-4" aria-hidden="true" />
                    </BaseButton>
                    <BaseButton
                      v-if="isAdmin"
                      size="sm"
                      variant="ghost"
                      :aria-label="`Arquivar ${a.name}`"
                      title="Arquivar"
                      @click="archive(a)"
                    >
                      <Archive class="size-4" aria-hidden="true" />
                    </BaseButton>
                  </template>
                  <BaseButton size="sm" variant="secondary" @click="open(a)">Abrir</BaseButton>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="mt-3 text-xs text-muted">
        “Gestão/mês” soma os contratos ativos da empresa no CRM. Leads e conversas são os números da
        Meta no período.
      </p>
    </template>

    <!-- Novo cliente -->
    <SlideOver :open="creating" title="Novo cliente de tráfego" @close="creating = false">
      <form class="space-y-4" @submit.prevent="create.mutate()">
        <EntitySelect v-model="form.company" label="Empresa do CRM" placeholder="Buscar empresa…" />
        <BaseInput
          v-model="form.name"
          label="Nome no marketing (opcional)"
          :placeholder="form.company?.name ?? 'Ex.: Clínica Sorriso'"
        />
        <p class="text-xs text-muted">
          Ligar à empresa traz o valor da gestão (contratos ativos) para esta tela. Em seguida você
          conecta a conta de anúncios, a Página e o Instagram do cliente.
        </p>
        <BaseButton
          type="submit"
          :disabled="!form.company && !form.name.trim()"
          :loading="create.isPending.value"
        >
          Adicionar
        </BaseButton>
      </form>
    </SlideOver>

    <!-- Conexão com a Meta do cliente -->
    <SlideOver
      :open="!!connecting"
      :title="`Meta de ${connecting?.name ?? ''}`"
      width="max-w-3xl"
      @close="closeConnect"
    >
      <MetaSettings v-if="connecting" :key="connecting.id" :account="connecting.id" />
    </SlideOver>

    <!-- Link só leitura -->
    <SlideOver
      :open="!!sharing"
      :title="`Relatório de ${sharing?.name ?? ''}`"
      @close="sharing = null"
    >
      <div v-if="sharing" class="space-y-4">
        <p class="text-sm text-muted">
          Uma página com os números da Meta dos últimos 30 dias (investimento, alcance, leads, custo
          por lead e campanhas). O cliente abre sem login e não vê nada do seu CRM.
        </p>
        <SecretBox
          v-if="sharing.report_link && link.data.value"
          label="Link do relatório"
          :value="link.data.value.url"
          hint="Para outro período, acrescente ?days=7 ou ?days=90 no fim."
        />
        <div v-if="isAdmin" class="flex flex-wrap gap-2">
          <BaseButton :loading="newLink.isPending.value" @click="newLink.mutate()">
            <Link2 class="size-4" aria-hidden="true" />
            {{ sharing.report_link ? 'Trocar link' : 'Gerar link' }}
          </BaseButton>
          <BaseButton v-if="sharing.report_link" variant="ghost" @click="revokeLink">
            Desativar
          </BaseButton>
        </div>
        <a
          :href="marketingApi.reportPdfUrl(sharing.id, params)"
          class="inline-flex items-center gap-2 text-sm text-brand hover:underline"
        >
          <FileDown class="size-4" aria-hidden="true" /> Baixar PDF do período escolhido
        </a>
      </div>
    </SlideOver>

    <!-- Leads do cliente -->
    <SlideOver
      :open="!!leadsOf"
      :title="`Leads de ${leadsOf?.name ?? ''}`"
      width="max-w-3xl"
      @close="leadsOf = null"
    >
      <div v-if="leadsOf" class="space-y-4">
        <p class="text-sm text-muted">
          Leads dos formulários (Lead Ads) deste cliente. Eles não entram nos seus contatos; o
          evento <code>marketing.client_lead</code> avisa o n8n para repassar ao cliente.
        </p>
        <BaseButton
          v-if="leads.data.value?.length"
          variant="secondary"
          size="sm"
          @click="exportLeads"
        >
          <Download class="size-4" aria-hidden="true" /> Exportar CSV
        </BaseButton>
        <SkeletonBlock v-if="leads.isPending.value" class="h-32" />
        <p v-else-if="!leads.data.value?.length" class="text-sm text-muted">Nenhum lead ainda.</p>
        <ul v-else class="divide-y divide-border text-sm">
          <li v-for="l in leads.data.value" :key="l.id" class="py-2.5">
            <p>
              {{ l.name || 'Sem nome' }}
              <span class="text-xs text-muted">· {{ formatDateTime(l.created_at) }}</span>
            </p>
            <p class="text-xs text-muted">
              {{ [l.phone, l.email, l.city, l.utm_campaign].filter(Boolean).join(' · ') }}
            </p>
            <p v-if="l.message" class="mt-1 whitespace-pre-line text-xs">{{ l.message }}</p>
          </li>
        </ul>
      </div>
    </SlideOver>
  </div>
</template>
