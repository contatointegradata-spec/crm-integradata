<script setup>
/**
 * Campanhas da Meta (espelho local, sincronizado a cada hora). Daqui dá para criar pelo
 * assistente, ativar/pausar e mudar o orçamento diário dos conjuntos — sem abrir o Gerenciador.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { ExternalLink, Plus, RefreshCw, Target } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import MoneyInput from '@/components/ui/MoneyInput.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import SlideOver from '@/components/ui/SlideOver.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import CampaignWizard from '@/features/marketing/CampaignWizard.vue'
import { deliveryOf, fmtInt, OBJECTIVES } from '@/features/marketing/constants'
import { useMarketingAccounts } from '@/composables/useMarketingAccounts'
import { marketingApi } from '@/lib/crm'
import { errorMessage, formatBRL, formatDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')

const conn = useQuery({ queryKey: ['marketing', 'connection'], queryFn: marketingApi.connection })
const list = useQuery({
  queryKey: ['marketing', 'campaigns'],
  queryFn: () => marketingApi.campaigns({ days: 30 }),
  enabled: () => !!conn.data.value?.connected,
})
const invalidate = () => qc.invalidateQueries({ queryKey: ['marketing'] })

const sync = useMutation({
  mutationFn: () => marketingApi.sync(30),
  onSuccess: () => {
    invalidate()
    toast.success('Campanhas atualizadas')
  },
  onError: (err) => toast.error(errorMessage(err)),
})

// Detalhe
const openId = ref(null)
const detail = useQuery({
  queryKey: computed(() => ['marketing', 'campaign', openId.value]),
  queryFn: () => marketingApi.campaign(openId.value),
  enabled: () => !!openId.value,
})

const toggle = useMutation({
  mutationFn: ({ id, status }) => marketingApi.setStatus(id, status),
  onSuccess: (c) => {
    invalidate()
    toast.success(c.status === 'ACTIVE' ? 'Campanha ativada' : 'Campanha pausada')
    // Problemas que a Meta apontou (anúncio em análise, reprovado, falta de pagamento...).
    lastIssues.value = c.issues ?? []
    if (lastIssues.value.length) {
      toast.info(`A Meta avisou: ${lastIssues.value[0]}`, { duration: 10000 })
    }
  },
  onError: (err) => toast.error(errorMessage(err)),
})
const lastIssues = ref([])

// Campanha ligada, mas algum conjunto/anúncio desligado: nada é veiculado.
// (Acontecia com campanhas criadas pelo assistente antes desta correção.)
const childrenOff = computed(() => {
  const d = detail.data.value
  if (!d || d.status !== 'ACTIVE') return false
  const off = (items) => items.length > 0 && items.every((i) => i.status !== 'ACTIVE')
  return off(d.adsets) || off(d.ads)
})

async function askToggle(c) {
  const activate = c.status !== 'ACTIVE'
  if (activate) {
    const ok = await confirm({
      title: `Ativar “${c.name}”?`,
      message:
        'A Meta começa a veicular (e cobrar) assim que aprovar o anúncio. Você pode pausar a qualquer momento por aqui.',
      confirmLabel: 'Ativar',
    })
    if (!ok) return
  }
  toggle.mutate({ id: c.external_id, status: activate ? 'ACTIVE' : 'PAUSED' })
}

const budgets = ref({})
const saveBudget = useMutation({
  mutationFn: ({ id, value }) => marketingApi.setBudget(id, value),
  onSuccess: () => {
    invalidate()
    toast.success('Orçamento atualizado na Meta')
  },
  onError: (err) => toast.error(errorMessage(err)),
})

const wizardOpen = ref(false)
function onCreated(campaign) {
  wizardOpen.value = false
  invalidate()
  openId.value = campaign.external_id
}
const managerUrl = (id) =>
  `https://adsmanager.facebook.com/adsmanager/manage/campaigns?selected_campaign_ids=${id}`
// Conta escolhida no topo (Integradata ou cliente de tráfego)
const { connectRoute } = useMarketingAccounts()
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Campanhas</h1>
        <p class="mt-1 text-sm text-muted">
          Crie, pause e ajuste orçamentos. Números dos últimos 30 dias.
        </p>
      </div>
      <div v-if="conn.data.value?.connected" class="flex gap-2">
        <BaseButton variant="secondary" :loading="sync.isPending.value" @click="sync.mutate()">
          <RefreshCw class="size-4" aria-hidden="true" />
          Sincronizar
        </BaseButton>
        <BaseButton
          v-if="isAdmin"
          :disabled="!conn.data.value?.ad_account_id"
          @click="wizardOpen = true"
        >
          <Plus class="size-4" aria-hidden="true" />
          Nova campanha
        </BaseButton>
      </div>
    </header>

    <div v-if="conn.isPending.value || list.isPending.value" class="space-y-3">
      <SkeletonBlock v-for="i in 3" :key="i" class="h-16" />
    </div>
    <div v-else-if="!conn.data.value?.connected" class="card">
      <EmptyState
        :icon="Target"
        title="Conecte a Meta"
        description="As campanhas aparecem aqui depois de conectar a conta de anúncios."
      >
        <RouterLink
          :to="connectRoute"
          class="inline-flex h-9 items-center rounded-md bg-brand px-4 text-sm text-white hover:bg-brand-hover"
        >
          Conectar a Meta
        </RouterLink>
      </EmptyState>
    </div>
    <div v-else-if="!list.data.value?.length" class="card">
      <EmptyState
        :icon="Target"
        title="Nenhuma campanha"
        description="Crie a primeira pelo assistente ou clique em Sincronizar para trazer as que já existem."
      />
    </div>
    <div v-else class="card overflow-x-auto">
      <table class="w-full min-w-[860px] text-sm">
        <thead class="border-b border-border text-left text-xs text-muted">
          <tr>
            <th class="px-4 py-2.5 font-normal">Campanha</th>
            <th class="px-4 py-2.5 font-normal">Status</th>
            <th class="px-4 py-2.5 text-right font-normal">Investido (30d)</th>
            <th class="px-4 py-2.5 text-right font-normal">Impressões</th>
            <th class="px-4 py-2.5 text-right font-normal">Resultados</th>
            <th class="px-4 py-2.5 text-right font-normal">Ações</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-border">
          <tr
            v-for="c in list.data.value"
            :key="c.external_id"
            class="transition-colors duration-fast hover:bg-surface"
          >
            <td class="px-4 py-3">
              <button
                type="button"
                class="text-left hover:underline"
                @click="openId = c.external_id"
              >
                {{ c.name }}
              </button>
              <p class="text-xs text-muted">
                {{ OBJECTIVES[c.objective] ?? c.objective }} · {{ c.adsets }} conjunto(s) ·
                {{ c.ads }} anúncio(s)
                <template v-if="c.created_in_crm"> · criada no CRM</template>
              </p>
            </td>
            <td class="px-4 py-3">
              <StatusBadge :tone="deliveryOf(c.effective_status).tone">
                {{ deliveryOf(c.effective_status).label }}
              </StatusBadge>
            </td>
            <td class="px-4 py-3 text-right tabular-nums">{{ formatBRL(c.spend) }}</td>
            <td class="px-4 py-3 text-right tabular-nums">{{ fmtInt(c.impressions) }}</td>
            <td class="px-4 py-3 text-right tabular-nums">
              <template v-if="c.leads">{{ fmtInt(c.leads) }} lead(s)</template>
              <template v-else-if="c.messages">{{ fmtInt(c.messages) }} conversa(s)</template>
              <template v-else>{{ fmtInt(c.link_clicks) }} clique(s)</template>
            </td>
            <td class="px-4 py-3 text-right">
              <BaseButton
                v-if="isAdmin && ['ACTIVE', 'PAUSED'].includes(c.status)"
                size="sm"
                variant="secondary"
                :loading="toggle.isPending.value && toggle.variables.value?.id === c.external_id"
                @click="askToggle(c)"
              >
                {{ c.status === 'ACTIVE' ? 'Pausar' : 'Ativar' }}
              </BaseButton>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <SlideOver
      :open="!!openId"
      :title="detail.data.value?.name ?? 'Campanha'"
      width="max-w-2xl"
      @close="openId = null"
    >
      <div v-if="detail.data.value" class="space-y-6 p-5 text-sm">
        <div class="flex flex-wrap items-center gap-2">
          <StatusBadge :tone="deliveryOf(detail.data.value.effective_status).tone">
            {{ deliveryOf(detail.data.value.effective_status).label }}
          </StatusBadge>
          <span class="text-muted">{{
            OBJECTIVES[detail.data.value.objective] ?? detail.data.value.objective
          }}</span>
          <a
            :href="managerUrl(detail.data.value.external_id)"
            target="_blank"
            rel="noopener"
            class="ml-auto inline-flex items-center gap-1 text-brand-fg hover:underline"
          >
            Abrir no Gerenciador <ExternalLink class="size-3.5" aria-hidden="true" />
          </a>
        </div>
        <div
          v-if="childrenOff"
          role="alert"
          class="rounded-md border border-warning/30 bg-warning-soft px-3 py-2.5 text-[13px] text-warning-fg"
        >
          <p>
            A campanha está ligada, mas o conjunto ou o anúncio está desligado. Assim a Meta não
            veicula nada.
          </p>
          <BaseButton
            v-if="isAdmin"
            size="sm"
            class="mt-2"
            :loading="toggle.isPending.value"
            @click="toggle.mutate({ id: detail.data.value.external_id, status: 'ACTIVE' })"
          >
            Ligar conjunto e anúncio
          </BaseButton>
        </div>
        <ul
          v-if="lastIssues.length"
          class="space-y-1 rounded-lg border border-border p-3 text-xs text-muted"
        >
          <li class="font-medium text-fg">A Meta apontou:</li>
          <li v-for="(issue, i) in lastIssues" :key="i">{{ issue }}</li>
        </ul>
        <p v-if="detail.data.value.synced_at" class="text-xs text-muted">
          Atualizado em {{ formatDateTime(detail.data.value.synced_at) }}
        </p>

        <section>
          <h3 class="mb-2 font-medium">Conjuntos de anúncios</h3>
          <ul class="space-y-3">
            <li
              v-for="s in detail.data.value.adsets"
              :key="s.external_id"
              class="rounded-lg border border-border p-3"
            >
              <div class="flex items-center justify-between gap-2">
                <span>{{ s.name }}</span>
                <StatusBadge :tone="deliveryOf(s.effective_status).tone">
                  {{ deliveryOf(s.effective_status).label }}
                </StatusBadge>
              </div>
              <p class="mt-1 text-xs text-muted">
                Otimização: {{ s.optimization_goal ?? '—' }}
                <template v-if="s.targeting?.geo_locations?.cities?.length">
                  · {{ s.targeting.geo_locations.cities.length }} cidade(s)</template
                >
              </p>
              <form
                v-if="isAdmin && s.daily_budget !== null"
                class="mt-3 flex items-end gap-2"
                @submit.prevent="
                  saveBudget.mutate({
                    id: s.external_id,
                    value: budgets[s.external_id] ?? s.daily_budget,
                  })
                "
              >
                <MoneyInput
                  :model-value="budgets[s.external_id] ?? s.daily_budget"
                  label="Orçamento diário"
                  class="w-44"
                  @update:model-value="(v) => (budgets[s.external_id] = v)"
                />
                <BaseButton type="submit" size="sm" :loading="saveBudget.isPending.value">
                  Salvar
                </BaseButton>
              </form>
              <p v-else-if="s.daily_budget" class="mt-1 text-xs text-muted">
                Orçamento: {{ formatBRL(s.daily_budget) }}/dia
              </p>
            </li>
          </ul>
          <p class="mt-2 text-xs text-muted">
            A Meta permite até 4 mudanças de orçamento por hora em cada conjunto.
          </p>
        </section>

        <section>
          <h3 class="mb-2 font-medium">Anúncios</h3>
          <ul class="space-y-2">
            <li
              v-for="a in detail.data.value.ads"
              :key="a.external_id"
              class="flex items-center gap-3 rounded-lg border border-border p-2"
            >
              <img
                v-if="a.thumbnail_url"
                :src="a.thumbnail_url"
                alt=""
                class="size-12 rounded object-cover"
              />
              <span class="flex-1">{{ a.name }}</span>
              <StatusBadge :tone="deliveryOf(a.effective_status).tone">
                {{ deliveryOf(a.effective_status).label }}
              </StatusBadge>
            </li>
          </ul>
        </section>
      </div>
    </SlideOver>

    <CampaignWizard :open="wizardOpen" @close="wizardOpen = false" @created="onCreated" />
  </div>
</template>
