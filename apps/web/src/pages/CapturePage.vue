<script setup>
/**
 * Captura de leads: fontes (site, n8n, Meta...) com token e regras, e o log de tudo o que chegou.
 * O webhook público é POST /api/v1/capture/webhook/{identificador} com o header X-Capture-Token.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import {
  Inbox,
  KeyRound,
  Pencil,
  Plus,
  RefreshCw,
  RotateCcw,
  Trash2,
  Webhook,
} from 'lucide-vue-next'
import { computed, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import FormsSection from '@/features/capture/FormsSection.vue'
import SourceFormDialog from '@/features/capture/SourceFormDialog.vue'
import { captureApi } from '@/lib/crm'
import { errorMessage, formatDateTime, timeAgo } from '@/lib/format'

const EVENT_STATUS = {
  created: { label: 'Novo contato', tone: 'success' },
  updated: { label: 'Contato existente', tone: 'info' },
  error: { label: 'Erro', tone: 'danger' },
}

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()

const sources = useQuery({ queryKey: ['capture', 'sources'], queryFn: captureApi.sources })

const filterSource = ref(null)
const filterStatus = ref(null)
const params = computed(() => ({
  source_id: filterSource.value || null,
  status: filterStatus.value || null,
  limit: 50,
}))
const events = useQuery({
  queryKey: computed(() => ['capture', 'events', params.value]),
  queryFn: () => captureApi.events(params.value),
  refetchInterval: 30_000, // o log se atualiza sozinho enquanto a tela está aberta
})
const sourceName = (id, slug) => sources.data.value?.find((s) => s.id === id)?.name ?? slug

const invalidate = () => qc.invalidateQueries({ queryKey: ['capture'] })

// --- Fontes ---
const editing = ref(null)
const formOpen = ref(false)
const revealed = ref(null) // { source, token } logo após criar ou gerar novo token

function openForm(source = null) {
  editing.value = source
  formOpen.value = true
}
function onSaved(result) {
  formOpen.value = false
  invalidate()
  if (result.token) revealed.value = { source: result, token: result.token }
  else toast.success('Fonte salva')
}

const rotate = useMutation({
  mutationFn: (id) => captureApi.rotateToken(id),
  onSuccess: (result) => {
    invalidate()
    revealed.value = { source: result, token: result.token }
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function askRotate(source) {
  const ok = await confirm({
    title: `Gerar novo token para “${source.name}”?`,
    message: 'O token atual para de funcionar na hora. Atualize o n8n/site com o novo.',
    confirmLabel: 'Gerar novo token',
    danger: true,
  })
  if (ok) rotate.mutate(source.id)
}

const toggle = useMutation({
  mutationFn: (s) => captureApi.updateSource(s.id, { is_active: !s.is_active }),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})
const remove = useMutation({
  mutationFn: (id) => captureApi.removeSource(id),
  onSuccess: () => {
    invalidate()
    toast.success('Fonte excluída')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function askRemove(source) {
  const ok = await confirm({
    title: `Excluir a fonte “${source.name}”?`,
    message: 'Envios com este token passam a ser recusados. O histórico de capturas é mantido.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(source.id)
}

function curlExample(source, token) {
  return [
    `curl -X POST '${source.webhook_url}' \\`,
    `  -H 'Content-Type: application/json' \\`,
    `  -H 'X-Capture-Token: ${token ?? '<token>'}' \\`,
    `  -d '{"name":"Maria Silva","whatsapp":"34999990000","business_type":"Clínica","message":"Quero automatizar a agenda"}'`,
  ].join('\n')
}

// --- Log ---
const reprocess = useMutation({
  mutationFn: (id) => captureApi.reprocess(id),
  onSuccess: () => {
    invalidate()
    qc.invalidateQueries({ queryKey: ['contacts'] })
    toast.success('Captura reprocessada')
  },
  onError: (err) => {
    invalidate()
    toast.error(errorMessage(err))
  },
})

const sourceOptions = computed(() =>
  (sources.data.value ?? []).map((s) => ({ value: s.id, label: s.name })),
)
const statusOptions = Object.entries(EVENT_STATUS).map(([value, s]) => ({ value, label: s.label }))
const rows = computed(() => events.data.value?.items ?? [])
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Captura</h1>
        <p class="mt-1 max-w-2xl text-sm text-muted">
          Leads que chegam do site, do n8n e de outras origens entram aqui automaticamente: viram
          contato, oportunidade e tarefa de primeiro contato.
        </p>
      </div>
      <BaseButton @click="openForm()">
        <Plus class="size-4" aria-hidden="true" />
        Nova fonte
      </BaseButton>
    </header>

    <!-- Fontes -->
    <section aria-labelledby="sources-title" class="mb-10">
      <h2 id="sources-title" class="mb-3 text-[15px] font-normal">Fontes</h2>
      <div v-if="sources.isPending.value" class="grid gap-3 md:grid-cols-2">
        <SkeletonBlock v-for="i in 2" :key="i" class="h-36" />
      </div>
      <div v-else-if="!sources.data.value?.length" class="card">
        <EmptyState
          :icon="Inbox"
          title="Nenhuma fonte ainda"
          description="Crie uma fonte para cada origem de leads (ex.: “site”). Você recebe uma URL e um token para colar no n8n."
        >
          <BaseButton @click="openForm()">Criar primeira fonte</BaseButton>
        </EmptyState>
      </div>
      <ul v-else class="grid gap-3 md:grid-cols-2">
        <li v-for="s in sources.data.value" :key="s.id" class="card flex flex-col gap-3 p-4">
          <div class="flex items-start justify-between gap-3">
            <div class="min-w-0">
              <p class="flex items-center gap-2 text-[15px]">
                {{ s.name }}
                <StatusBadge :tone="s.is_active ? 'success' : 'neutral'">
                  {{ s.is_active ? 'Ativa' : 'Desativada' }}
                </StatusBadge>
              </p>
              <p class="mt-0.5 text-xs text-muted">
                <code>{{ s.slug }}</code> · token …{{ s.token_hint }} ·
                {{
                  s.last_captured_at
                    ? `último lead ${timeAgo(s.last_captured_at)}`
                    : 'nenhum lead ainda'
                }}
              </p>
            </div>
            <div class="flex shrink-0 gap-1">
              <button
                type="button"
                class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-fg"
                :aria-label="`Editar ${s.name}`"
                @click="openForm(s)"
              >
                <Pencil class="size-4" aria-hidden="true" />
              </button>
              <button
                type="button"
                class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-fg"
                :aria-label="`Gerar novo token para ${s.name}`"
                @click="askRotate(s)"
              >
                <KeyRound class="size-4" aria-hidden="true" />
              </button>
              <button
                type="button"
                class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-danger"
                :aria-label="`Excluir ${s.name}`"
                @click="askRemove(s)"
              >
                <Trash2 class="size-4" aria-hidden="true" />
              </button>
            </div>
          </div>
          <SecretBox label="URL do webhook" :value="s.webhook_url" />
          <ul class="flex flex-wrap gap-1.5 text-xs text-muted">
            <li v-for="t in s.tag_names" :key="t">
              <StatusBadge>{{ t }}</StatusBadge>
            </li>
            <li>{{ s.create_opportunity ? '· cria oportunidade' : '· sem oportunidade' }}</li>
            <li>{{ s.create_task ? '· cria tarefa' : '· sem tarefa' }}</li>
            <li v-if="s.owner">· responsável: {{ s.owner.name }}</li>
          </ul>
          <div>
            <BaseButton variant="secondary" size="sm" @click="toggle.mutate(s)">
              {{ s.is_active ? 'Desativar' : 'Ativar' }}
            </BaseButton>
          </div>
        </li>
      </ul>
    </section>

    <FormsSection :sources="sources.data.value ?? []" />

    <!-- Log de capturas -->
    <section aria-labelledby="log-title">
      <div class="mb-3 flex flex-wrap items-end justify-between gap-3">
        <h2 id="log-title" class="text-[15px] font-normal">Log de capturas</h2>
        <div class="flex flex-wrap items-end gap-2">
          <BaseSelect
            v-model="filterSource"
            size="sm"
            placeholder="Todas as fontes"
            :options="sourceOptions"
            aria-label="Filtrar por fonte"
          />
          <BaseSelect
            v-model="filterStatus"
            size="sm"
            placeholder="Todos os resultados"
            :options="statusOptions"
            aria-label="Filtrar por resultado"
          />
          <BaseButton
            variant="ghost"
            size="sm"
            :loading="events.isFetching.value"
            aria-label="Atualizar log"
            @click="events.refetch()"
          >
            <RefreshCw class="size-4" aria-hidden="true" />
          </BaseButton>
        </div>
      </div>

      <div class="card overflow-x-auto p-0">
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b border-border text-left text-xs text-muted">
              <th class="px-4 py-2.5 font-normal">Quando</th>
              <th class="px-4 py-2.5 font-normal">Fonte</th>
              <th class="px-4 py-2.5 font-normal">Resultado</th>
              <th class="px-4 py-2.5 font-normal">Contato</th>
              <th class="px-4 py-2.5 font-normal"><span class="sr-only">Ações</span></th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="events.isPending.value">
              <td colspan="5" class="px-4 py-6"><SkeletonBlock class="h-6" /></td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="5" class="px-4 py-10 text-center text-muted">
                Nenhuma captura ainda. Os envios aparecem aqui assim que chegarem.
              </td>
            </tr>
            <tr
              v-for="e in rows"
              :key="e.id"
              class="border-b border-border last:border-0 hover:bg-surface"
            >
              <td class="whitespace-nowrap px-4 py-2.5" :title="formatDateTime(e.created_at)">
                {{ timeAgo(e.created_at) }}
              </td>
              <td class="px-4 py-2.5">{{ sourceName(e.source_id, e.source_slug) }}</td>
              <td class="px-4 py-2.5">
                <StatusBadge :tone="EVENT_STATUS[e.status]?.tone">
                  {{ EVENT_STATUS[e.status]?.label ?? e.status }}
                </StatusBadge>
                <p v-if="e.error" class="mt-1 max-w-md text-xs text-danger-fg">{{ e.error }}</p>
              </td>
              <td class="px-4 py-2.5">
                <RouterLink
                  v-if="e.contact"
                  :to="`/contatos/${e.contact.id}`"
                  class="hover:underline"
                >
                  {{ e.contact.name }}
                </RouterLink>
                <span v-else class="text-subtle">—</span>
                <RouterLink
                  v-if="e.opportunity_id"
                  :to="`/pipeline/${e.opportunity_id}`"
                  class="ml-2 text-xs text-muted hover:underline"
                >
                  oportunidade
                </RouterLink>
              </td>
              <td class="px-4 py-2.5 text-right">
                <BaseButton
                  v-if="e.status === 'error' && e.source_id"
                  variant="secondary"
                  size="sm"
                  :loading="reprocess.isPending.value && reprocess.variables.value === e.id"
                  @click="reprocess.mutate(e.id)"
                >
                  <RotateCcw class="size-3.5" aria-hidden="true" />
                  Reprocessar
                </BaseButton>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="mt-3 flex items-center gap-1.5 text-xs text-muted">
        <Webhook class="size-3.5" aria-hidden="true" />
        Para avisar o n8n quando um lead chega ou muda de etapa, use Configurações → Webhooks de
        saída.
      </p>
    </section>

    <SourceFormDialog
      :open="formOpen"
      :source="editing"
      @close="formOpen = false"
      @saved="onSaved"
    />

    <BaseDialog
      :open="!!revealed"
      :title="`Token da fonte “${revealed?.source.name ?? ''}”`"
      width="max-w-2xl"
      @close="revealed = null"
    >
      <div v-if="revealed" class="space-y-4">
        <p class="rounded-md bg-warning-soft px-3 py-2 text-sm text-warning-fg">
          Copie o token agora: por segurança ele não aparece de novo. Se perder, gere outro.
        </p>
        <SecretBox label="URL do webhook" :value="revealed.source.webhook_url" />
        <SecretBox
          label="Token"
          :value="revealed.token"
          hint="Envie no header X-Capture-Token (no n8n: credencial “Header Auth”)."
        />
        <SecretBox
          label="Exemplo de envio (curl)"
          :value="curlExample(revealed.source, revealed.token)"
        />
        <div class="flex justify-end">
          <BaseButton @click="revealed = null">Pronto, copiei</BaseButton>
        </div>
      </div>
    </BaseDialog>
  </div>
</template>
