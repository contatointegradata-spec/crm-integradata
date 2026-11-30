<script setup>
import { refDebounced } from '@vueuse/core'
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import {
  Copy,
  Download,
  ExternalLink,
  MessageCircle,
  Search,
  Upload,
  UserPlus,
  Users,
} from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BulkBar from '@/components/ui/BulkBar.vue'
import DataTable from '@/components/ui/DataTable.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SavedViewsMenu from '@/components/ui/SavedViewsMenu.vue'
import SlideOver from '@/components/ui/SlideOver.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import TagBadge from '@/components/ui/TagBadge.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { useUrlFilters } from '@/composables/useUrlFilters'
import ContactDetail from '@/features/contacts/ContactDetail.vue'
import ImportDialog from '@/features/imports/ImportDialog.vue'
import TagPicker from '@/features/tags/TagPicker.vue'
import { contactsApi, tagsApi, usersApi } from '@/lib/crm'
import { CONTACT_STATUS, errorMessage, formatPhone, timeAgo, whatsappLink } from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const route = useRoute()
const router = useRouter()

const { filters, setFilters, reset, active } = useUrlFilters({
  q: '',
  status: [],
  tag_id: [],
  owner_id: '',
  sort: '-created_at',
})

// Campo de busca local com debounce; a URL só muda depois de 250 ms sem digitar.
const search = ref(filters.value.q)
const debounced = refDebounced(search, 250)
watch(debounced, (q) => setFilters({ q }))
watch(
  () => filters.value.q,
  (q) => (search.value = q),
)

const apiParams = computed(() => ({ ...filters.value, limit: 50 }))
const list = useInfiniteQuery({
  queryKey: computed(() => ['contacts', 'list', apiParams.value]),
  queryFn: ({ pageParam }) => contactsApi.list({ ...apiParams.value, cursor: pageParam }),
  initialPageParam: null,
  getNextPageParam: (last) => last.next_cursor ?? undefined,
})
const rows = computed(() => list.data.value?.pages.flatMap((p) => p.items) ?? [])

const { data: tags } = useQuery({ queryKey: ['tags'], queryFn: () => tagsApi.list() })
const { data: users } = useQuery({ queryKey: ['users'], queryFn: usersApi, staleTime: 300_000 })

const statusOptions = Object.entries(CONTACT_STATUS).map(([value, s]) => ({
  value,
  label: s.label,
}))
const tagOptions = computed(() => (tags.value ?? []).map((t) => ({ value: t.id, label: t.name })))
const userOptions = computed(() => (users.value ?? []).map((u) => ({ value: u.id, label: u.name })))

function toggleStatus(value) {
  const current = filters.value.status
  setFilters({
    status: current.includes(value) ? current.filter((s) => s !== value) : [...current, value],
  })
}

const columns = [
  { key: 'name', label: 'Nome', sortKey: 'name' },
  { key: 'company', label: 'Empresa' },
  { key: 'status', label: 'Status' },
  { key: 'phone', label: 'Telefone' },
  { key: 'city', label: 'Cidade', class: 'hidden xl:table-cell' },
  { key: 'tags', label: 'Tags' },
  { key: 'last_activity_at', label: 'Última interação', sortKey: 'last_activity_at' },
  { key: 'created_at', label: 'Criado', sortKey: 'created_at', class: 'hidden xl:table-cell' },
]

// --- painel lateral (?id= na URL: o link abre direto no contato)
const openId = computed(() => route.query.id ?? null)
function openRow(row) {
  router.replace({ query: { ...route.query, id: row.id } })
}
function closePanel() {
  const { id: _id, ...rest } = route.query
  router.replace({ query: rest })
}

// --- edição inline do status direto na tabela
const updateStatus = useMutation({
  mutationFn: ({ id, status }) => contactsApi.update(id, { status }),
  onSuccess: (contact) => {
    qc.setQueryData(['contacts', contact.id], contact)
    qc.invalidateQueries({ queryKey: ['contacts', 'list'] })
  },
  onError: (err) => toast.error(errorMessage(err)),
})

// --- ações em massa
const selected = ref([])
const bulkTags = ref([])
const bulkStatus = ref(null)

const bulk = useMutation({
  mutationFn: (body) => contactsApi.bulk({ ids: selected.value, ...body }),
  onSuccess: (res, body) => {
    const ids = [...selected.value]
    qc.invalidateQueries({ queryKey: ['contacts'] })
    qc.invalidateQueries({ queryKey: ['tags'] })
    if (body.action === 'delete') {
      toast.info(`${res.affected} contato(s) excluído(s)`, {
        action: {
          label: 'Desfazer',
          onClick: () =>
            contactsApi
              .bulk({ ids, action: 'restore' })
              .then(() => qc.invalidateQueries({ queryKey: ['contacts'] })),
        },
      })
    } else {
      toast.success(`${res.affected} contato(s) atualizado(s)`)
    }
    selected.value = []
    bulkTags.value = []
    bulkStatus.value = null
  },
  onError: (err) => toast.error(errorMessage(err)),
})

watch(bulkTags, (ids) => {
  if (ids.length) bulk.mutate({ action: 'add_tags', tag_ids: ids })
})
watch(bulkStatus, (status) => {
  if (status) bulk.mutate({ action: 'set_status', status })
})

async function bulkDelete() {
  const ok = await confirm({
    title: `Excluir ${selected.value.length} contato(s)?`,
    message: 'Eles vão para a lixeira. Dá para desfazer logo em seguida.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) bulk.mutate({ action: 'delete' })
}

function exportCsv() {
  const { sort: _s, ...params } = filters.value
  window.location.href = contactsApi.exportUrl(params)
}

const importOpen = ref(false)
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Contatos</h1>
        <p class="mt-1 text-sm text-muted">Pessoas, status de relacionamento e histórico.</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <BaseButton variant="ghost" size="sm" @click="router.push('/contatos/duplicados')">
          <Copy class="size-4" aria-hidden="true" /> Duplicados
        </BaseButton>
        <BaseButton variant="secondary" size="sm" @click="importOpen = true">
          <Upload class="size-4" aria-hidden="true" /> Importar
        </BaseButton>
        <BaseButton variant="secondary" size="sm" @click="exportCsv">
          <Download class="size-4" aria-hidden="true" /> Exportar
        </BaseButton>
        <BaseButton size="sm" @click="ui.openCreate('contact')">
          <UserPlus class="size-4" aria-hidden="true" /> Novo contato
        </BaseButton>
      </div>
    </header>

    <!-- Filtros -->
    <div class="mb-4 flex flex-wrap items-center gap-2">
      <label class="relative min-w-[220px] flex-1 sm:max-w-sm">
        <span class="sr-only">Buscar contatos</span>
        <Search
          class="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle"
          aria-hidden="true"
        />
        <input
          v-model="search"
          type="search"
          placeholder="Nome, e-mail, telefone, empresa…"
          class="h-9 w-full rounded-md border border-border bg-bg pl-9 pr-3 text-sm font-light placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
        />
      </label>
      <div class="flex flex-wrap gap-1" role="group" aria-label="Filtrar por status">
        <button
          v-for="opt in statusOptions"
          :key="opt.value"
          type="button"
          :aria-pressed="filters.status.includes(opt.value)"
          class="h-8 rounded-full border px-3 text-[13px] transition-colors duration-fast"
          :class="
            filters.status.includes(opt.value)
              ? 'border-brand bg-brand-soft text-brand-fg'
              : 'border-border text-muted hover:border-border-strong hover:text-fg'
          "
          @click="toggleStatus(opt.value)"
        >
          {{ opt.label }}
        </button>
      </div>
      <BaseSelect
        :model-value="filters.tag_id[0] ?? null"
        size="sm"
        class="w-40"
        placeholder="Todas as tags"
        aria-label="Filtrar por tag"
        :options="tagOptions"
        @update:model-value="(v) => setFilters({ tag_id: v ? [v] : [] })"
      />
      <BaseSelect
        v-if="userOptions.length > 1"
        :model-value="filters.owner_id || null"
        size="sm"
        class="w-40"
        placeholder="Todos os responsáveis"
        aria-label="Filtrar por responsável"
        :options="userOptions"
        @update:model-value="(v) => setFilters({ owner_id: v })"
      />
      <button
        v-if="active"
        type="button"
        class="text-[13px] text-brand hover:underline"
        @click="reset"
      >
        Limpar filtros
      </button>
      <div class="ml-auto">
        <SavedViewsMenu
          storage-key="contacts"
          :current="filters"
          :can-save="active"
          @apply="(f) => router.replace({ query: f })"
        />
      </div>
    </div>

    <DataTable
      v-model:selected="selected"
      :sort="filters.sort"
      :rows="rows"
      :columns="columns"
      :loading="list.isPending.value"
      :has-more="list.hasNextPage.value"
      :loading-more="list.isFetchingNextPage.value"
      aria-label="Lista de contatos"
      @update:sort="(sort) => setFilters({ sort })"
      @load-more="list.fetchNextPage()"
      @row-click="openRow"
    >
      <template #cell-name="{ row }">
        <div class="flex items-center gap-3">
          <UserAvatar :name="row.name" size="sm" />
          <div class="min-w-0">
            <p class="truncate font-normal text-fg">{{ row.name }}</p>
            <p v-if="row.emails[0]" class="truncate text-xs text-muted">
              {{ row.emails[0].email }}
            </p>
          </div>
        </div>
      </template>
      <template #cell-company="{ row }">
        <span class="text-muted">{{ row.company?.name ?? '' }}</span>
      </template>
      <template #cell-status="{ row }">
        <!-- edição inline: troca o status sem abrir o contato -->
        <label class="relative inline-flex" @click.stop>
          <span class="sr-only">Status de {{ row.name }}</span>
          <select
            :value="row.status"
            class="absolute inset-0 cursor-pointer opacity-0"
            @change="(e) => updateStatus.mutate({ id: row.id, status: e.target.value })"
          >
            <option v-for="opt in statusOptions" :key="opt.value" :value="opt.value">
              {{ opt.label }}
            </option>
          </select>
          <StatusBadge :tone="CONTACT_STATUS[row.status]?.tone">
            {{ CONTACT_STATUS[row.status]?.label }}
          </StatusBadge>
        </label>
      </template>
      <template #cell-phone="{ row }">
        <span v-if="row.phones[0]" class="inline-flex items-center gap-1.5 whitespace-nowrap">
          {{ formatPhone(row.phones[0].phone) }}
          <a
            v-if="row.phones[0].is_whatsapp"
            :href="whatsappLink(row.phones[0].phone)"
            target="_blank"
            rel="noopener"
            class="text-success hover:text-success-fg"
            :aria-label="`WhatsApp de ${row.name}`"
            @click.stop
          >
            <MessageCircle class="size-3.5" aria-hidden="true" />
          </a>
        </span>
      </template>
      <template #cell-city="{ row }">
        <span class="text-muted">{{ [row.city, row.state].filter(Boolean).join(' - ') }}</span>
      </template>
      <template #cell-tags="{ row }">
        <div class="flex max-w-[220px] flex-wrap gap-1">
          <TagBadge v-for="tag in row.tags.slice(0, 3)" :key="tag.id" :tag="tag" />
          <span v-if="row.tags.length > 3" class="text-xs text-muted"
            >+{{ row.tags.length - 3 }}</span
          >
        </div>
      </template>
      <template #cell-last_activity_at="{ row }">
        <span class="whitespace-nowrap text-muted">{{ timeAgo(row.last_activity_at) || '—' }}</span>
      </template>
      <template #cell-created_at="{ row }">
        <span class="whitespace-nowrap text-muted">{{ timeAgo(row.created_at) }}</span>
      </template>
      <template #empty>
        <EmptyState
          :icon="Users"
          :title="active ? 'Nenhum contato com esses filtros' : 'Nenhum contato ainda'"
          :description="
            active
              ? 'Tente outros filtros ou limpe a busca.'
              : 'Cadastre o primeiro contato ou importe uma planilha CSV.'
          "
        >
          <template v-if="!active">
            <BaseButton variant="secondary" size="sm" @click="importOpen = true">
              <Upload class="size-4" aria-hidden="true" /> Importar CSV
            </BaseButton>
            <BaseButton size="sm" @click="ui.openCreate('contact')">
              <UserPlus class="size-4" aria-hidden="true" /> Novo contato
            </BaseButton>
          </template>
        </EmptyState>
      </template>
    </DataTable>

    <BulkBar :count="selected.length" @clear="selected = []">
      <TagPicker v-model="bulkTags" label="Adicionar tag" />
      <BaseSelect
        v-model="bulkStatus"
        size="sm"
        class="w-40"
        placeholder="Mudar status…"
        aria-label="Mudar status dos selecionados"
        :options="statusOptions"
      />
      <BaseButton variant="ghost" size="sm" class="text-danger-fg" @click="bulkDelete">
        Excluir
      </BaseButton>
    </BulkBar>

    <SlideOver :open="Boolean(openId)" title="Contato" @close="closePanel">
      <template #actions>
        <RouterLink
          v-if="openId"
          :to="`/contatos/${openId}`"
          class="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[13px] text-muted hover:bg-surface-muted hover:text-fg"
        >
          <ExternalLink class="size-3.5" aria-hidden="true" /> Abrir página
        </RouterLink>
      </template>
      <ContactDetail v-if="openId" :id="openId" compact @deleted="closePanel" />
    </SlideOver>

    <ImportDialog :open="importOpen" entity="contacts" @close="importOpen = false" />
  </div>
</template>
