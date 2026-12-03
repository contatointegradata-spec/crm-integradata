<script setup>
/**
 * Públicos de remarketing da conta de anúncios: quem interagiu com a Página/Instagram,
 * visitantes do site (pixel), contatos do CRM (lista de clientes) e semelhantes.
 * Daqui dá para criar, reenviar a lista do CRM, excluir e abrir uma campanha já com o público.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Megaphone, Plus, RefreshCw, Trash2, Upload, Users } from 'lucide-vue-next'
import { computed, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import SlideOver from '@/components/ui/SlideOver.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import CampaignWizard from '@/features/marketing/CampaignWizard.vue'
import { fmtInt } from '@/features/marketing/constants'
import { useMarketingAccounts } from '@/composables/useMarketingAccounts'
import { marketingApi, tagsApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const KINDS = {
  page: { label: 'Interagiu com a Página', hint: 'Curtiu, comentou, visitou ou mandou mensagem.' },
  instagram: { label: 'Interagiu no Instagram', hint: 'Perfil, publicações, anúncios ou Direct.' },
  website: { label: 'Visitou o site', hint: 'Pelo pixel: todos os visitantes ou um evento.' },
  customer_list: {
    label: 'Contatos do CRM',
    hint: 'Lista de clientes (e-mail e telefone em hash).',
  },
  lookalike: { label: 'Semelhante', hint: 'Pessoas parecidas com um público seu.' },
  other: { label: 'Criado na Meta', hint: '' },
}

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')

const conn = useQuery({ queryKey: ['marketing', 'connection'], queryFn: marketingApi.connection })
const list = useQuery({
  queryKey: ['marketing', 'audiences'],
  queryFn: marketingApi.audiences,
  enabled: () => !!conn.data.value?.ad_account_id,
})
const options = useQuery({
  queryKey: ['marketing', 'audience-options'],
  queryFn: marketingApi.audienceOptions,
  staleTime: Infinity,
})
const tags = useQuery({ queryKey: ['tags', 'list'], queryFn: () => tagsApi.list() })
const invalidate = () => qc.invalidateQueries({ queryKey: ['marketing', 'audiences'] })
const onError = (err) => toast.error(errorMessage(err))

const sync = useMutation({
  mutationFn: marketingApi.syncAudiences,
  onSuccess: (rows) => {
    qc.setQueryData(['marketing', 'audiences'], rows)
    toast.success('Públicos atualizados com a Meta')
  },
  onError,
})
const upload = useMutation({
  mutationFn: (id) => marketingApi.uploadAudience(id),
  onSuccess: (a) => {
    invalidate()
    toast.success(`${fmtInt(a.last_upload_count)} contato(s) reenviados para a Meta`)
  },
  onError,
})
const remove = useMutation({
  mutationFn: (id) => marketingApi.removeAudience(id),
  onSuccess: () => {
    invalidate()
    toast.success('Público excluído')
  },
  onError,
})
async function askRemove(a) {
  const ok = await confirm({
    title: `Excluir “${a.name}”?`,
    message: 'O público é apagado na Meta também. Campanhas que o usam deixam de usá-lo.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(a.external_id)
}

// --- Criar ---
const creating = ref(false)
const form = reactive({})
function openCreate(kind = 'page') {
  Object.assign(form, {
    kind,
    name: '',
    event: null,
    retention_days: 60,
    url_contains: '',
    tag_id: '',
    origin_id: null,
    ratio_pct: 1,
  })
  creating.value = true
}
const eventOptions = computed(() =>
  (options.data.value?.[form.kind] ?? []).map((e) => ({ value: e.key, label: e.label })),
)
const maxRetention = computed(() => options.data.value?.max_retention?.[form.kind] ?? 365)
const tagOptions = computed(() => [
  { value: '', label: 'Todos os contatos' },
  ...(tags.data.value ?? []).map((t) => ({
    value: t.id,
    label: `${t.name} (${t.contacts_count})`,
  })),
])
const originOptions = computed(() =>
  (list.data.value ?? [])
    .filter((a) => a.kind !== 'lookalike')
    .map((a) => ({ value: a.external_id, label: a.name })),
)
const formError = computed(() => {
  if (form.name?.trim().length < 3) return 'Dê um nome ao público.'
  if (['page', 'instagram', 'website'].includes(form.kind)) {
    if (!form.event) return 'Escolha a interação.'
    const d = Number(form.retention_days)
    if (!(d >= 1 && d <= maxRetention.value)) return `Período de 1 a ${maxRetention.value} dias.`
  }
  if (form.kind === 'lookalike' && !form.origin_id) return 'Escolha o público de origem.'
  return ''
})
const create = useMutation({
  mutationFn: () =>
    marketingApi.createAudience({
      kind: form.kind,
      name: form.name,
      event: form.event || null,
      retention_days: Number(form.retention_days),
      url_contains: form.url_contains,
      tag_id: form.tag_id || null,
      origin_id: form.origin_id || null,
      ratio_pct: Number(form.ratio_pct),
    }),
  onSuccess: () => {
    creating.value = false
    invalidate()
    toast.success('Público criado na Meta. O tamanho aparece em algumas horas.')
  },
  onError,
})

// Abrir uma campanha já com o público (remarketing)
const wizard = ref({ open: false, audiences: [] })
function useInCampaign(a) {
  wizard.value = { open: true, audiences: [a.external_id] }
}

const sizeOf = (a) => {
  if (a.size_lower == null) return '—'
  if (a.size_lower <= 1000 && (a.size_upper ?? 0) <= 1000) return 'menos de 1.000'
  return `${fmtInt(a.size_lower)}–${fmtInt(a.size_upper ?? a.size_lower)}`
}
// Conta escolhida no topo (Integradata ou cliente de tráfego)
const { isHouse, connectRoute } = useMarketingAccounts()
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Públicos</h1>
        <p class="mt-1 max-w-2xl text-sm text-muted">
          Quem já conhece a marca converte mais barato. Crie públicos de quem interagiu, visitou o
          site ou já é contato do CRM, e anuncie só para eles (remarketing).
        </p>
      </div>
      <div v-if="conn.data.value?.ad_account_id" class="flex gap-2">
        <BaseButton variant="secondary" :loading="sync.isPending.value" @click="sync.mutate()">
          <RefreshCw class="size-4" aria-hidden="true" />
          Sincronizar
        </BaseButton>
        <BaseButton v-if="isAdmin" @click="openCreate()">
          <Plus class="size-4" aria-hidden="true" />
          Novo público
        </BaseButton>
      </div>
    </header>

    <section class="card mb-6 p-4 text-sm">
      <h2 class="mb-2 font-medium">Funil recomendado para Página nova</h2>
      <ol class="list-decimal space-y-1 pl-5 text-muted">
        <li>
          <span class="text-fg">Engajamento</span> (seguidores, vídeo ou turbinar) para a região,
          por 1 a 2 semanas.
        </li>
        <li>
          Crie o público <span class="text-fg">“Interagiu com a Página/Instagram – 60 dias”</span>.
        </li>
        <li>
          Campanha de <span class="text-fg">Leads ou Vendas</span> só para esse público (Público
          Advantage+ desligado).
        </li>
        <li>
          Quando tiver clientes, crie a <span class="text-fg">lista do CRM</span> e um
          <span class="text-fg">semelhante 1%</span> para escalar.
        </li>
      </ol>
    </section>

    <div v-if="conn.isPending.value || (list.isPending.value && conn.data.value?.ad_account_id)">
      <SkeletonBlock v-for="i in 3" :key="i" class="mb-3 h-14" />
    </div>
    <div v-else-if="!conn.data.value?.ad_account_id" class="card">
      <EmptyState
        :icon="Users"
        title="Conecte a conta de anúncios"
        description="Os públicos ficam na conta de anúncios da Meta."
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
        :icon="Users"
        title="Nenhum público ainda"
        description="Crie o primeiro ou clique em Sincronizar para trazer os que já existem na Meta."
      />
    </div>
    <div v-else class="card overflow-x-auto">
      <table class="w-full min-w-[820px] text-sm">
        <thead class="border-b border-border text-left text-xs text-muted">
          <tr>
            <th class="px-4 py-2.5 font-normal">Público</th>
            <th class="px-4 py-2.5 font-normal">Tipo</th>
            <th class="px-4 py-2.5 text-right font-normal">Tamanho</th>
            <th class="px-4 py-2.5 font-normal">Situação</th>
            <th class="px-4 py-2.5 text-right font-normal">Ações</th>
          </tr>
        </thead>
        <tbody class="divide-y divide-border">
          <tr v-for="a in list.data.value" :key="a.external_id" class="hover:bg-surface">
            <td class="px-4 py-3">
              {{ a.name }}
              <p v-if="a.description" class="text-xs text-muted">{{ a.description }}</p>
              <p v-if="a.last_upload_at" class="text-xs text-muted">
                Enviado em {{ formatDateTime(a.last_upload_at) }} ·
                {{ fmtInt(a.last_upload_count) }} linha(s)
              </p>
            </td>
            <td class="px-4 py-3 text-muted">{{ KINDS[a.kind]?.label ?? a.kind }}</td>
            <td class="px-4 py-3 text-right tabular-nums">{{ sizeOf(a) }}</td>
            <td class="px-4 py-3 text-xs text-muted">{{ a.delivery_status ?? '—' }}</td>
            <td class="px-4 py-3">
              <div class="flex justify-end gap-1.5">
                <BaseButton
                  v-if="isAdmin"
                  size="sm"
                  variant="secondary"
                  title="Abrir uma campanha só para este público"
                  @click="useInCampaign(a)"
                >
                  <Megaphone class="size-3.5" aria-hidden="true" />
                  Anunciar
                </BaseButton>
                <BaseButton
                  v-if="isAdmin && a.kind === 'customer_list' && a.created_in_crm"
                  size="sm"
                  variant="ghost"
                  :loading="upload.isPending.value && upload.variables.value === a.external_id"
                  :aria-label="`Reenviar contatos de ${a.name}`"
                  title="Reenviar os contatos do CRM"
                  @click="upload.mutate(a.external_id)"
                >
                  <Upload class="size-3.5" aria-hidden="true" />
                </BaseButton>
                <BaseButton
                  v-if="isAdmin"
                  size="sm"
                  variant="ghost"
                  :aria-label="`Excluir ${a.name}`"
                  @click="askRemove(a)"
                >
                  <Trash2 class="size-3.5" aria-hidden="true" />
                </BaseButton>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <SlideOver :open="creating" title="Novo público" width="max-w-xl" @close="creating = false">
      <div class="space-y-5 p-5">
        <fieldset>
          <legend class="mb-2 text-[13px] text-muted">Tipo</legend>
          <div class="grid gap-2">
            <label
              v-for="k in ['page', 'instagram', 'website', 'customer_list', 'lookalike'].filter(
                (k) => isHouse || k !== 'customer_list',
              )"
              :key="k"
              class="cursor-pointer rounded-lg border px-3 py-2 transition-colors duration-fast"
              :class="
                form.kind === k
                  ? 'border-brand bg-brand-soft'
                  : 'border-border hover:border-border-strong'
              "
            >
              <input
                v-model="form.kind"
                type="radio"
                :value="k"
                class="sr-only"
                @change="form.event = null"
              />
              <span class="block text-sm font-medium">{{ KINDS[k].label }}</span>
              <span class="block text-xs text-muted">{{ KINDS[k].hint }}</span>
            </label>
          </div>
        </fieldset>
        <BaseInput
          v-model="form.name"
          label="Nome"
          placeholder="Ex.: Engajou no Instagram – 60 dias"
          maxlength="200"
        />
        <template v-if="['page', 'instagram', 'website'].includes(form.kind)">
          <BaseSelect
            v-model="form.event"
            label="Quem entra no público"
            :options="eventOptions"
            placeholder="Escolha"
          />
          <BaseInput
            v-model="form.retention_days"
            label="Nos últimos quantos dias"
            type="number"
            min="1"
            :max="maxRetention"
          />
          <BaseInput
            v-if="form.kind === 'website' && form.event === 'all'"
            v-model="form.url_contains"
            label="Só páginas cujo endereço contém (opcional)"
            placeholder="Ex.: /planos"
          />
          <p
            v-if="form.kind === 'website' && !conn.data.value?.pixel_id"
            class="text-sm text-warning-fg"
          >
            Precisa do pixel: configure em
            <RouterLink to="/marketing/pixel" class="underline">Pixel e conversões</RouterLink>.
          </p>
        </template>
        <template v-else-if="form.kind === 'customer_list'">
          <BaseSelect v-model="form.tag_id" label="Quais contatos" :options="tagOptions" />
          <p class="text-xs text-muted">
            Vão só e-mail, telefone, nome, cidade e UF em SHA-256 (a Meta não recebe o texto).
            Contatos que pediram para não receber (LGPD: opt-out) ficam de fora. Na primeira vez a
            Meta pede para aceitar os termos de públicos personalizados.
          </p>
        </template>
        <template v-else>
          <BaseSelect
            v-model="form.origin_id"
            label="Público de origem"
            :options="originOptions"
            placeholder="Escolha"
          />
          <BaseInput
            v-model="form.ratio_pct"
            label="Tamanho (% do Brasil, 1 = mais parecido)"
            type="number"
            min="1"
            max="10"
          />
          <p class="text-xs text-muted">A origem precisa ter pelo menos 100 pessoas no Brasil.</p>
        </template>
        <p v-if="formError" class="text-sm text-danger-fg" role="alert">{{ formError }}</p>
        <div class="flex justify-end gap-2">
          <BaseButton variant="ghost" @click="creating = false">Cancelar</BaseButton>
          <BaseButton
            :disabled="!!formError"
            :loading="create.isPending.value"
            @click="create.mutate()"
          >
            Criar na Meta
          </BaseButton>
        </div>
      </div>
    </SlideOver>

    <CampaignWizard
      :open="wizard.open"
      initial-goal="sales_whatsapp"
      :initial-audiences="wizard.audiences"
      @close="wizard.open = false"
      @created="wizard.open = false"
    />
  </div>
</template>
