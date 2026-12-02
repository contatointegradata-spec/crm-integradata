<script setup>
/** Log de auditoria: quem fez o quê e quando (somente leitura). */
import { useInfiniteQuery } from '@tanstack/vue-query'
import { ChevronDown, ChevronRight } from 'lucide-vue-next'
import { computed, reactive, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import { auditApi } from '@/lib/crm'
import { formatDateTime } from '@/lib/format'

// Rótulos dos prefixos de ação mais comuns (o resto aparece como veio).
const AREAS = [
  { value: 'auth.', label: 'Acesso (login, senha)' },
  { value: 'contact.', label: 'Contatos' },
  { value: 'company.', label: 'Empresas' },
  { value: 'opportunity.', label: 'Oportunidades' },
  { value: 'contract.', label: 'Contratos' },
  { value: 'task.', label: 'Tarefas' },
  { value: 'capture.', label: 'Captura de leads' },
  { value: 'form.', label: 'Formulários' },
  { value: 'automation.', label: 'Automações' },
  { value: 'webhook.', label: 'Webhooks' },
  { value: 'api_key.', label: 'API Keys' },
  { value: 'marketing.', label: 'Marketing' },
]

const filters = reactive({ action: null, date_from: '', date_to: '' })
const params = computed(() => ({ ...filters, limit: 50 }))
const audit = useInfiniteQuery({
  queryKey: computed(() => ['audit', params.value]),
  queryFn: ({ pageParam }) => auditApi({ ...params.value, cursor: pageParam }),
  initialPageParam: null,
  getNextPageParam: (last) => last.next_cursor,
})
const rows = computed(() => audit.data.value?.pages.flatMap((p) => p.items) ?? [])
const open = ref(null)

function summary(changes) {
  if (!changes) return ''
  return Object.keys(changes).slice(0, 4).join(', ')
}
</script>

<template>
  <div>
    <div class="mb-4 grid gap-3 sm:grid-cols-3">
      <BaseSelect v-model="filters.action" label="Área" :options="AREAS" placeholder="Todas" />
      <BaseInput v-model="filters.date_from" label="De" type="date" />
      <BaseInput v-model="filters.date_to" label="Até" type="date" />
    </div>

    <p v-if="audit.isPending.value" class="text-sm text-muted">Carregando…</p>
    <p v-else-if="!rows.length" class="text-sm text-muted">Nenhum evento no período.</p>
    <ul v-else class="divide-y divide-border rounded-lg border border-border">
      <li v-for="item in rows" :key="item.id" class="text-sm">
        <button
          type="button"
          class="flex w-full items-center gap-3 px-3 py-2.5 text-left transition-colors duration-fast hover:bg-surface-muted"
          :aria-expanded="open === item.id"
          @click="open = open === item.id ? null : item.id"
        >
          <component
            :is="open === item.id ? ChevronDown : ChevronRight"
            class="size-4 shrink-0 text-muted"
            aria-hidden="true"
          />
          <code class="shrink-0 text-[13px]">{{ item.action }}</code>
          <span class="min-w-0 flex-1 truncate text-muted">{{ summary(item.changes) }}</span>
          <span class="hidden shrink-0 text-muted sm:inline">{{
            item.actor?.name ?? 'Sistema'
          }}</span>
          <time class="shrink-0 text-xs text-muted" :datetime="item.created_at">
            {{ formatDateTime(item.created_at) }}
          </time>
        </button>
        <dl v-if="open === item.id" class="space-y-1 bg-surface px-10 py-3 text-[13px]">
          <div class="flex gap-3">
            <dt class="w-24 text-muted">Quem</dt>
            <dd>{{ item.actor?.name ?? 'Sistema / integração' }}</dd>
          </div>
          <div v-if="item.entity_type" class="flex gap-3">
            <dt class="w-24 text-muted">Registro</dt>
            <dd>
              {{ item.entity_type }} · <code>{{ item.entity_id }}</code>
            </dd>
          </div>
          <div v-if="item.ip" class="flex gap-3">
            <dt class="w-24 text-muted">IP</dt>
            <dd>{{ item.ip }}</dd>
          </div>
          <div v-if="item.changes" class="flex gap-3">
            <dt class="w-24 shrink-0 text-muted">Detalhes</dt>
            <dd class="min-w-0">
              <pre class="whitespace-pre-wrap break-all font-mono text-xs">{{
                JSON.stringify(item.changes, null, 2)
              }}</pre>
            </dd>
          </div>
        </dl>
      </li>
    </ul>
    <BaseButton
      v-if="audit.hasNextPage.value"
      class="mt-4"
      variant="secondary"
      :loading="audit.isFetchingNextPage.value"
      @click="audit.fetchNextPage()"
    >
      Carregar mais
    </BaseButton>
  </div>
</template>
