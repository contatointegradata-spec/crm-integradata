<script setup>
/**
 * Prospecção por nicho (ADR-064).
 * - Nichos: um roteiro por tag. Marcar a tag numa empresa põe a empresa na fila.
 * - Fila: o worker libera uma empresa por vez para o n8n (fluxo 09), que escreve a
 *   1ª mensagem com IA e envia pelo WhatsApp.
 * - Configurações: modo teste (tudo vai para o número do dono), janela, limite e intervalo.
 */
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Pencil, Plus, Radar, Trash2 } from 'lucide-vue-next'
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import NicheDialog from '@/features/prospecting/NicheDialog.vue'
import { describeCounts, ITEM_STATUS } from '@/features/prospecting/constants'
import { prospectingApi, tagsApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'

const qc = useQueryClient()
const toast = useToast()
const confirm = useConfirm()

const TABS = [
  { key: 'niches', label: 'Nichos' },
  { key: 'queue', label: 'Fila' },
  { key: 'settings', label: 'Configurações' },
]
const tab = ref('niches')

const settings = useQuery({
  queryKey: ['prospecting', 'settings'],
  queryFn: prospectingApi.settings,
})
const niches = useQuery({ queryKey: ['prospecting', 'niches'], queryFn: prospectingApi.niches })
const tags = useQuery({ queryKey: ['tags'], queryFn: () => tagsApi.list() })

function refreshAll() {
  qc.invalidateQueries({ queryKey: ['prospecting'] })
}

// --- Nichos --------------------------------------------------------------------------------
const dialog = reactive({ open: false, niche: null })
const usedTagIds = computed(() => (niches.data.value ?? []).map((n) => n.tag_id))
function openNiche(niche = null) {
  Object.assign(dialog, { open: true, niche })
}
function onSaved() {
  dialog.open = false
  toast.success('Nicho salvo. A automação “Prospecção · tag” foi atualizada.')
  refreshAll()
  qc.invalidateQueries({ queryKey: ['automations'] })
}
const removeNiche = useMutation({
  mutationFn: (id) => prospectingApi.removeNiche(id),
  onSuccess: () => {
    toast.success('Nicho excluído.')
    refreshAll()
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function askRemove(niche) {
  const ok = await confirm({
    title: `Excluir o nicho ${niche.name}?`,
    message: 'A automação e a fila deste nicho também são apagadas. A tag continua existindo.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) removeNiche.mutate(niche.id)
}

// --- Fila ----------------------------------------------------------------------------------
const filters = reactive({ status: null, niche_id: null })
const queueParams = computed(() => ({
  status: filters.status || undefined,
  niche_id: filters.niche_id || undefined,
  limit: 50,
}))
const queue = useInfiniteQuery({
  queryKey: computed(() => ['prospecting', 'items', queueParams.value]),
  queryFn: ({ pageParam }) => prospectingApi.items({ ...queueParams.value, cursor: pageParam }),
  initialPageParam: null,
  getNextPageParam: (last) => last.next_cursor ?? undefined,
  enabled: computed(() => tab.value === 'queue'),
  refetchInterval: 30_000, // a fila anda sozinha (worker); atualiza a cada 30 s
})
const rows = computed(() => queue.data.value?.pages.flatMap((p) => p.items) ?? [])
const nicheOptions = computed(() =>
  (niches.data.value ?? []).map((n) => ({ value: n.id, label: n.name })),
)
const statusOptions = Object.entries(ITEM_STATUS).map(([value, s]) => ({ value, label: s.label }))

const cancelItem = useMutation({
  mutationFn: (id) => prospectingApi.cancel(id),
  onSuccess: refreshAll,
  onError: (err) => toast.error(errorMessage(err)),
})
const clearQueue = useMutation({
  mutationFn: () => prospectingApi.cancelQueued({ niche_id: filters.niche_id || undefined }),
  onSuccess: (res) => {
    toast.success(`${res.cancelled} empresa(s) tiradas da fila.`)
    refreshAll()
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function askClear() {
  const ok = await confirm({
    title: 'Esvaziar a fila?',
    message: 'As empresas que ainda não receberam mensagem saem da fila (nada é apagado).',
    confirmLabel: 'Esvaziar',
    danger: true,
  })
  if (ok) clearQueue.mutate()
}

// --- Configurações -------------------------------------------------------------------------
const form = reactive({})
watch(
  () => settings.data.value,
  (s) => {
    if (!s) return
    Object.assign(form, {
      test_mode: s.test_mode,
      test_phone: s.test_phone ?? '',
      paused: s.paused,
      daily_limit: s.daily_limit,
      start_hour: s.start_hour,
      end_hour: s.end_hour,
      weekdays_only: s.weekdays_only,
      min_gap_minutes: s.min_gap_minutes,
      max_gap_minutes: s.max_gap_minutes,
    })
  },
  { immediate: true },
)
const saveSettings = useMutation({
  mutationFn: () => prospectingApi.saveSettings({ ...form, test_phone: form.test_phone || null }),
  onSuccess: (saved) => {
    qc.setQueryData(['prospecting', 'settings'], saved)
    toast.success('Configurações salvas.')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function onSaveSettings() {
  if (settings.data.value?.test_mode && !form.test_mode) {
    const ok = await confirm({
      title: 'Desligar o modo teste?',
      message:
        'A partir de agora as mensagens vão para os números reais das empresas, no horário configurado.',
      confirmLabel: 'Desligar e enviar de verdade',
      danger: true,
    })
    if (!ok) return
  }
  saveSettings.mutate()
}

// Faixa de avisos no topo (o que impede ou muda o envio).
const notices = computed(() => {
  const s = settings.data.value
  if (!s) return []
  const out = []
  if (!s.has_endpoint) {
    out.push({
      tone: 'warning',
      text: 'Nenhum webhook ativo assina o evento prospect.due: a fila não anda.',
      link: { name: 'settings', query: { secao: 'integracoes' } },
      linkLabel: 'Configurar webhook',
    })
  }
  if (s.paused) out.push({ tone: 'warning', text: 'Envios pausados.' })
  if (s.test_mode) {
    out.push({
      tone: 'brand',
      text: `Modo teste ligado: todas as mensagens vão para ${s.test_phone || '(número não informado)'}.`,
    })
  }
  return out
})
</script>

<template>
  <div class="space-y-5">
    <header class="flex flex-wrap items-end gap-3">
      <div>
        <h1 class="text-lg font-medium">Prospecção</h1>
        <p class="text-sm text-muted">
          Marque a tag de um nicho nas empresas: cada uma recebe uma 1ª mensagem no WhatsApp,
          escrita pela IA com o roteiro do nicho, no ritmo configurado.
        </p>
      </div>
      <div v-if="settings.data.value" class="ml-auto text-right text-xs text-muted">
        <p>
          Hoje: <span class="tabular-nums text-fg">{{ settings.data.value.sent_today }}</span> de
          {{ settings.data.value.daily_limit }}
        </p>
        <p>
          Na fila: <span class="tabular-nums text-fg">{{ settings.data.value.queued }}</span>
        </p>
      </div>
    </header>

    <ul v-if="notices.length" class="space-y-2">
      <li
        v-for="n in notices"
        :key="n.text"
        role="status"
        class="flex flex-wrap items-center gap-2 rounded-md border border-border px-3 py-2 text-[13px]"
      >
        <StatusBadge :tone="n.tone">{{ n.tone === 'brand' ? 'Teste' : 'Atenção' }}</StatusBadge>
        <span class="text-muted">{{ n.text }}</span>
        <RouterLink
          v-if="n.link"
          :to="n.link"
          class="text-brand-fg underline-offset-2 hover:underline"
        >
          {{ n.linkLabel }}
        </RouterLink>
      </li>
    </ul>

    <div role="tablist" aria-label="Seções da prospecção" class="flex gap-1 border-b border-border">
      <button
        v-for="t in TABS"
        :id="`tab-${t.key}`"
        :key="t.key"
        type="button"
        role="tab"
        :aria-selected="tab === t.key"
        :aria-controls="`panel-${t.key}`"
        class="-mb-px border-b-2 px-3 py-2 text-sm transition-colors duration-150"
        :class="
          tab === t.key ? 'border-brand text-fg' : 'border-transparent text-muted hover:text-fg'
        "
        @click="tab = t.key"
      >
        {{ t.label }}
      </button>
    </div>

    <!-- Nichos -->
    <section
      v-if="tab === 'niches'"
      id="panel-niches"
      role="tabpanel"
      aria-labelledby="tab-niches"
      class="space-y-3"
    >
      <div class="flex items-center gap-2">
        <p class="text-sm text-muted">
          Um nicho por tag. Depois, em
          <RouterLink :to="{ name: 'companies' }" class="text-brand-fg hover:underline">
            Empresas
          </RouterLink>
          , selecione as empresas e use “Adicionar tag”.
        </p>
        <BaseButton size="sm" class="ml-auto" @click="openNiche()">
          <Plus class="size-4" aria-hidden="true" />
          Novo nicho
        </BaseButton>
      </div>
      <EmptyState
        v-if="niches.data.value && !niches.data.value.length"
        :icon="Radar"
        title="Nenhum nicho ainda"
        description="Crie um nicho para cada tag (Barbearia, Clínicas, Agro...) com as dores e a oferta."
      />
      <ul class="grid gap-3 md:grid-cols-2">
        <li v-for="n in niches.data.value ?? []" :key="n.id" class="card space-y-2 p-4">
          <div class="flex items-start gap-2">
            <div class="min-w-0">
              <p class="font-medium">{{ n.name }}</p>
              <p class="text-xs text-muted">Tag: {{ n.tag_name }}</p>
            </div>
            <StatusBadge :tone="n.is_active ? 'success' : 'neutral'" class="ml-auto">
              {{ n.is_active ? 'Ativo' : 'Desativado' }}
            </StatusBadge>
          </div>
          <p v-if="n.offer" class="line-clamp-2 text-sm text-muted">{{ n.offer }}</p>
          <p class="text-xs text-subtle">{{ describeCounts(n.counts) }}</p>
          <div class="flex gap-1">
            <BaseButton size="sm" variant="ghost" @click="openNiche(n)">
              <Pencil class="size-4" aria-hidden="true" />
              Editar roteiro
            </BaseButton>
            <BaseButton
              size="sm"
              variant="ghost"
              :aria-label="`Excluir nicho ${n.name}`"
              @click="askRemove(n)"
            >
              <Trash2 class="size-4" aria-hidden="true" />
            </BaseButton>
          </div>
        </li>
      </ul>
    </section>

    <!-- Fila -->
    <section
      v-else-if="tab === 'queue'"
      id="panel-queue"
      role="tabpanel"
      aria-labelledby="tab-queue"
      class="space-y-3"
    >
      <div class="flex flex-wrap gap-2">
        <BaseSelect
          v-model="filters.status"
          size="sm"
          class="w-48"
          aria-label="Situação"
          placeholder="Todas as situações"
          :options="statusOptions"
        />
        <BaseSelect
          v-model="filters.niche_id"
          size="sm"
          class="w-48"
          aria-label="Nicho"
          placeholder="Todos os nichos"
          :options="nicheOptions"
        />
        <BaseButton
          size="sm"
          variant="ghost"
          class="ml-auto"
          :loading="clearQueue.isPending.value"
          @click="askClear"
        >
          Esvaziar fila
        </BaseButton>
      </div>
      <EmptyState
        v-if="!queue.isPending.value && !rows.length"
        :icon="Radar"
        title="Fila vazia"
        description="Quando uma empresa receber a tag de um nicho ativo, ela aparece aqui."
      />
      <div v-else class="overflow-x-auto rounded-lg border border-border">
        <table class="w-full text-sm">
          <thead class="text-left text-xs text-muted">
            <tr class="border-b border-border">
              <th class="px-3 py-2 font-normal">Empresa</th>
              <th class="px-3 py-2 font-normal">Nicho</th>
              <th class="px-3 py-2 font-normal">Situação</th>
              <th class="hidden px-3 py-2 font-normal md:table-cell">Mensagem</th>
              <th class="px-3 py-2 font-normal">Quando</th>
              <th class="px-3 py-2"><span class="sr-only">Ações</span></th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="r in rows"
              :key="r.id"
              class="border-b border-border align-top last:border-0"
            >
              <td class="px-3 py-2">
                <RouterLink
                  :to="{ name: 'company', params: { id: r.company_id } }"
                  class="hover:underline"
                >
                  {{ r.company_name }}
                </RouterLink>
                <span class="block text-xs text-subtle">{{
                  r.phone || r.company_phone || '—'
                }}</span>
              </td>
              <td class="px-3 py-2 text-muted">{{ r.niche_name }}</td>
              <td class="px-3 py-2">
                <StatusBadge :tone="ITEM_STATUS[r.status]?.tone ?? 'neutral'">
                  {{ ITEM_STATUS[r.status]?.label ?? r.status }}
                </StatusBadge>
                <span v-if="r.reason" class="mt-1 block text-xs text-subtle">{{ r.reason }}</span>
              </td>
              <td class="hidden max-w-md px-3 py-2 text-xs text-muted md:table-cell">
                <p class="line-clamp-3 whitespace-pre-line" :title="r.message ?? ''">
                  {{ r.message ?? '—' }}
                </p>
              </td>
              <td class="whitespace-nowrap px-3 py-2 text-xs text-muted">
                {{ formatDateTime(r.sent_at ?? r.dispatched_at ?? r.created_at) }}
              </td>
              <td class="px-3 py-2 text-right">
                <BaseButton
                  v-if="r.status === 'queued' || r.status === 'dispatched'"
                  size="sm"
                  variant="ghost"
                  @click="cancelItem.mutate(r.id)"
                >
                  Cancelar
                </BaseButton>
                <RouterLink
                  v-else-if="r.contact_id"
                  :to="{ name: 'contact', params: { id: r.contact_id } }"
                  class="text-xs text-brand-fg hover:underline"
                >
                  Ver contato
                </RouterLink>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <BaseButton
        v-if="queue.hasNextPage.value"
        variant="secondary"
        size="sm"
        :loading="queue.isFetchingNextPage.value"
        @click="queue.fetchNextPage()"
      >
        Carregar mais
      </BaseButton>
    </section>

    <!-- Configurações -->
    <section
      v-else
      id="panel-settings"
      role="tabpanel"
      aria-labelledby="tab-settings"
      class="max-w-2xl"
    >
      <form v-if="settings.data.value" class="space-y-5" @submit.prevent="onSaveSettings">
        <fieldset class="card space-y-3 p-4">
          <legend class="sr-only">Modo teste</legend>
          <BaseCheckbox v-model="form.test_mode" label="Modo teste" />
          <p class="text-xs text-muted">
            Ligado: todas as mensagens vão para o número abaixo, com o nome da empresa no texto, a
            cada 1 minuto e fora do horário também. Nada é criado no funil. Responda pelo seu
            WhatsApp para testar o atendimento da IA com o roteiro do nicho.
          </p>
          <BaseInput
            v-model="form.test_phone"
            label="Número de teste (seu WhatsApp)"
            placeholder="(34) 99999-0000"
            :required="form.test_mode"
          />
        </fieldset>

        <fieldset class="card space-y-3 p-4">
          <legend class="sr-only">Ritmo</legend>
          <p class="text-sm font-medium">Ritmo dos envios reais</p>
          <div class="grid gap-3 sm:grid-cols-3">
            <BaseInput
              v-model.number="form.daily_limit"
              label="Limite por dia"
              type="number"
              min="1"
              max="200"
              required
            />
            <BaseInput
              v-model.number="form.start_hour"
              label="Das (hora)"
              type="number"
              min="0"
              max="23"
              required
            />
            <BaseInput
              v-model.number="form.end_hour"
              label="Até (hora)"
              type="number"
              min="1"
              max="24"
              required
            />
          </div>
          <div class="grid gap-3 sm:grid-cols-2">
            <BaseInput
              v-model.number="form.min_gap_minutes"
              label="Intervalo mínimo (min)"
              type="number"
              min="1"
              max="240"
              required
            />
            <BaseInput
              v-model.number="form.max_gap_minutes"
              label="Intervalo máximo (min)"
              type="number"
              min="1"
              max="240"
              required
            />
          </div>
          <BaseCheckbox v-model="form.weekdays_only" label="Só de segunda a sexta" />
          <p class="text-xs text-muted">
            Entre uma mensagem e outra o CRM sorteia uma espera entre o mínimo e o máximo: o
            WhatsApp vê um ritmo humano. Horário de Brasília.
          </p>
        </fieldset>

        <div class="flex items-center justify-between gap-2">
          <BaseCheckbox v-model="form.paused" label="Pausar todos os envios" />
          <BaseButton type="submit" :loading="saveSettings.isPending.value">Salvar</BaseButton>
        </div>
      </form>
    </section>

    <NicheDialog
      :open="dialog.open"
      :niche="dialog.niche"
      :tags="tags.data.value ?? []"
      :used-tag-ids="usedTagIds"
      @close="dialog.open = false"
      @saved="onSaved"
    />
  </div>
</template>
