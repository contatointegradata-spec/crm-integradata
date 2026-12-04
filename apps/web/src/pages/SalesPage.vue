<script setup>
/**
 * Vendas (ADR-060): pedidos que chegaram da Kiwify e da Shopify. Cada pedido pago já virou
 * contato (cliente) e oportunidade ganha; reembolsos vão para Perdido; carrinhos abandonados
 * viram leads com a tag "carrinho-abandonado" para o follow-up.
 */
import { useInfiniteQuery, useQuery } from '@tanstack/vue-query'
import { ShoppingBag } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { salesApi } from '@/lib/crm'
import { formatBRL, formatDateTime } from '@/lib/format'

const STATUS = {
  paid: { label: 'Pago', tone: 'success' },
  pending: { label: 'Aguardando pagamento', tone: 'warning' },
  refunded: { label: 'Reembolsado', tone: 'danger' },
  canceled: { label: 'Cancelado', tone: 'neutral' },
  abandoned: { label: 'Carrinho abandonado', tone: 'neutral' },
}
const PROVIDER = { kiwify: 'Kiwify', shopify: 'Shopify' }

const days = ref(30)
const provider = ref(null)
const status = ref(null)

const summary = useQuery({
  queryKey: computed(() => ['sales', 'summary', days.value]),
  queryFn: () => salesApi.summary({ days: days.value }),
})
const channels = useQuery({ queryKey: ['sales', 'channels'], queryFn: salesApi.channels })
const anyConfigured = computed(() => (channels.data.value ?? []).some((c) => c.configured))

const params = computed(() => ({
  provider: provider.value || undefined,
  status: status.value || undefined,
  limit: 50,
}))
const list = useInfiniteQuery({
  queryKey: computed(() => ['sales', 'orders', params.value]),
  queryFn: ({ pageParam }) => salesApi.orders({ ...params.value, cursor: pageParam }),
  initialPageParam: null,
  getNextPageParam: (last) => last.next_cursor ?? undefined,
})
const rows = computed(() => list.data.value?.pages.flatMap((p) => p.items) ?? [])

const tiles = computed(() => {
  const s = summary.data.value
  if (!s) return []
  return [
    { label: 'Vendas pagas', value: s.paid_count },
    { label: 'Faturamento', value: formatBRL(s.paid_total) },
    { label: 'Aguardando pagamento', value: s.pending_count },
    { label: 'Reembolsos', value: s.refunded_count },
    { label: 'Carrinhos abandonados', value: s.abandoned_count },
  ]
})

const utm = (t) =>
  Object.entries(t ?? {})
    .map(([k, v]) => `${k.replace('utm_', '')}: ${v}`)
    .join(' · ')
</script>

<template>
  <div class="space-y-5">
    <header class="flex flex-wrap items-end gap-3">
      <div>
        <h1 class="text-lg font-medium">Vendas</h1>
        <p class="text-sm text-muted">
          Pedidos da Kiwify e da Shopify. Venda paga vira cliente e oportunidade ganha.
        </p>
      </div>
      <BaseSelect
        v-model="days"
        size="sm"
        class="ml-auto w-40"
        aria-label="Período do resumo"
        :options="[
          { value: 7, label: 'Últimos 7 dias' },
          { value: 30, label: 'Últimos 30 dias' },
          { value: 90, label: 'Últimos 90 dias' },
        ]"
      />
    </header>

    <div
      v-if="channels.data.value && !anyConfigured"
      role="status"
      class="rounded-md border border-border px-3 py-2.5 text-[13px] text-muted"
    >
      Nenhuma plataforma configurada ainda.
      <RouterLink
        :to="{ name: 'settings', query: { secao: 'integracoes' } }"
        class="text-brand-fg underline-offset-2 hover:underline"
      >
        Configurar Kiwify ou Shopify
      </RouterLink>
    </div>

    <ul class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
      <li v-for="t in tiles" :key="t.label" class="card p-3">
        <p class="text-xs text-muted">{{ t.label }}</p>
        <p class="mt-1 text-lg font-light tabular-nums">{{ t.value }}</p>
      </li>
    </ul>

    <div class="flex flex-wrap gap-2">
      <BaseSelect
        v-model="provider"
        size="sm"
        class="w-52"
        aria-label="Plataforma"
        placeholder="Todas as plataformas"
        :options="Object.entries(PROVIDER).map(([value, label]) => ({ value, label }))"
      />
      <BaseSelect
        v-model="status"
        size="sm"
        class="w-52"
        aria-label="Situação"
        placeholder="Todas as situações"
        :options="Object.entries(STATUS).map(([value, s]) => ({ value, label: s.label }))"
      />
    </div>

    <EmptyState
      v-if="!list.isPending.value && !rows.length"
      :icon="ShoppingBag"
      title="Nenhum pedido ainda"
      description="Quando a Kiwify ou a Shopify avisarem uma venda, ela aparece aqui."
    />
    <div v-else class="overflow-x-auto rounded-lg border border-border">
      <table class="w-full text-sm">
        <thead class="text-left text-xs text-muted">
          <tr class="border-b border-border">
            <th class="px-3 py-2 font-normal">Data</th>
            <th class="px-3 py-2 font-normal">Cliente</th>
            <th class="px-3 py-2 font-normal">Produto</th>
            <th class="px-3 py-2 text-right font-normal">Valor</th>
            <th class="px-3 py-2 font-normal">Situação</th>
            <th class="hidden px-3 py-2 font-normal lg:table-cell">Origem</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="o in rows" :key="o.id" class="border-b border-border last:border-0">
            <td class="whitespace-nowrap px-3 py-2 text-muted">
              {{ formatDateTime(o.occurred_at) }}
              <span class="block text-xs text-subtle">
                {{ PROVIDER[o.provider] }} {{ o.reference ?? '' }}
              </span>
            </td>
            <td class="px-3 py-2">
              <RouterLink
                v-if="o.contact_id"
                :to="{ name: 'contact', params: { id: o.contact_id } }"
                class="hover:underline"
              >
                {{ o.customer_name || o.email || 'Contato' }}
              </RouterLink>
              <span v-else>{{ o.customer_name || o.email || '—' }}</span>
              <span v-if="o.email && o.customer_name" class="block text-xs text-subtle">
                {{ o.email }}
              </span>
            </td>
            <td class="px-3 py-2">{{ o.product ?? '—' }}</td>
            <td class="whitespace-nowrap px-3 py-2 text-right tabular-nums">
              {{ o.amount ? formatBRL(o.amount) : '—' }}
            </td>
            <td class="px-3 py-2">
              <StatusBadge :tone="STATUS[o.status]?.tone ?? 'neutral'">
                {{ STATUS[o.status]?.label ?? o.status }}
              </StatusBadge>
            </td>
            <td class="hidden px-3 py-2 text-xs text-muted lg:table-cell">
              {{ utm(o.tracking) || '—' }}
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <BaseButton
      v-if="list.hasNextPage.value"
      variant="secondary"
      size="sm"
      :loading="list.isFetchingNextPage.value"
      @click="list.fetchNextPage()"
    >
      Carregar mais
    </BaseButton>
  </div>
</template>
