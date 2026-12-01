<script setup>
/** Aba "Negócios" do contato/empresa: oportunidades e contratos do cliente. */
import { useQuery } from '@tanstack/vue-query'
import { Plus } from 'lucide-vue-next'
import { computed } from 'vue'

import StatusBadge from '@/components/ui/StatusBadge.vue'
import { contractsApi, opportunitiesApi } from '@/lib/crm'
import { CONTRACT_STATUS, OPP_STATUS, formatBRL } from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const props = defineProps({
  contact: { type: Object, default: null },
  company: { type: Object, default: null },
})
const ui = useUiStore()

const filter = computed(() =>
  props.contact ? { contact_id: props.contact.id } : { company_id: props.company.id },
)
const opps = useQuery({
  queryKey: computed(() => ['opportunities', 'list', { ...filter.value, sort: '-created_at' }]),
  queryFn: () => opportunitiesApi.list({ ...filter.value, sort: '-created_at' }),
})
const contracts = useQuery({
  queryKey: computed(() => ['contracts', 'list', filter.value]),
  queryFn: () => contractsApi.list(filter.value),
})
const refs = computed(() => ({
  contact: props.contact ? { id: props.contact.id, name: props.contact.name } : null,
  company: props.company
    ? { id: props.company.id, name: props.company.name }
    : (props.contact?.company ?? null),
}))
</script>

<template>
  <div class="space-y-6">
    <section>
      <div class="mb-2 flex items-center justify-between">
        <h3 class="text-[13px] text-muted">Oportunidades</h3>
        <button
          type="button"
          class="flex items-center gap-1 text-[13px] text-brand hover:underline"
          @click="ui.openCreate('opportunity', refs)"
        >
          <Plus class="size-3.5" aria-hidden="true" /> Oportunidade
        </button>
      </div>
      <div class="card divide-y divide-border">
        <RouterLink
          v-for="o in opps.data.value ?? []"
          :key="o.id"
          :to="`/pipeline/${o.id}`"
          class="flex items-center gap-3 px-4 py-3 hover:bg-surface"
        >
          <span class="min-w-0 flex-1">
            <span class="block truncate text-sm">{{ o.title }}</span>
            <span class="block text-xs tabular-nums text-muted">
              {{
                [o.value && formatBRL(o.value), o.mrr && `${formatBRL(o.mrr)}/mês`]
                  .filter(Boolean)
                  .join(' + ')
              }}
            </span>
          </span>
          <StatusBadge :tone="o.status === 'open' ? o.stage.color : OPP_STATUS[o.status].tone">
            {{ o.status === 'open' ? o.stage.name : OPP_STATUS[o.status].label }}
          </StatusBadge>
        </RouterLink>
        <p v-if="!opps.data.value?.length" class="px-4 py-6 text-center text-sm text-muted">
          Nenhuma oportunidade.
        </p>
      </div>
    </section>
    <section>
      <div class="mb-2 flex items-center justify-between">
        <h3 class="text-[13px] text-muted">Contratos</h3>
        <button
          type="button"
          class="flex items-center gap-1 text-[13px] text-brand hover:underline"
          @click="ui.openCreate('contract', refs)"
        >
          <Plus class="size-3.5" aria-hidden="true" /> Contrato
        </button>
      </div>
      <div class="card divide-y divide-border">
        <RouterLink
          v-for="c in contracts.data.value ?? []"
          :key="c.id"
          :to="`/contratos/${c.id}`"
          class="flex items-center gap-3 px-4 py-3 hover:bg-surface"
        >
          <span class="min-w-0 flex-1">
            <span class="block truncate text-sm">{{ c.number }} — {{ c.title }}</span>
            <span class="block text-xs tabular-nums text-muted">
              {{
                [
                  c.value && formatBRL(c.value),
                  c.monthly_value && `${formatBRL(c.monthly_value)}/mês`,
                ]
                  .filter(Boolean)
                  .join(' + ')
              }}
            </span>
          </span>
          <StatusBadge :tone="CONTRACT_STATUS[c.status].tone">{{
            CONTRACT_STATUS[c.status].label
          }}</StatusBadge>
        </RouterLink>
        <p v-if="!contracts.data.value?.length" class="px-4 py-6 text-center text-sm text-muted">
          Nenhum contrato.
        </p>
      </div>
    </section>
  </div>
</template>
