<script setup>
import { refDebounced } from '@vueuse/core'
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Building2, Copy, Download, ExternalLink, Plus, Search, Upload } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BulkBar from '@/components/ui/BulkBar.vue'
import DataTable from '@/components/ui/DataTable.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SavedViewsMenu from '@/components/ui/SavedViewsMenu.vue'
import SlideOver from '@/components/ui/SlideOver.vue'
import TagBadge from '@/components/ui/TagBadge.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { useUrlFilters } from '@/composables/useUrlFilters'
import CompanyDetail from '@/features/companies/CompanyDetail.vue'
import ImportDialog from '@/features/imports/ImportDialog.vue'
import TagPicker from '@/features/tags/TagPicker.vue'
import { companiesApi, tagsApi } from '@/lib/crm'
import { UFS, errorMessage, formatCnpj, formatPhone, timeAgo } from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const route = useRoute()
const router = useRouter()

const { filters, setFilters, reset, active } = useUrlFilters({
  q: '',
  tag_id: [],
  segment: '',
  city: '',
  state: '',
  sort: 'name',
})

const search = ref(filters.value.q)
const debounced = refDebounced(search, 250)
watch(debounced, (q) => setFilters({ q }))
watch(
  () => filters.value.q,
  (q) => (search.value = q),
)

const apiParams = computed(() => ({ ...filters.value, limit: 50 }))
const list = useInfiniteQuery({
  queryKey: computed(() => ['companies', 'list', apiParams.value]),
  queryFn: ({ pageParam }) => companiesApi.list({ ...apiParams.value, cursor: pageParam }),
  initialPageParam: null,
  getNextPageParam: (last) => last.next_cursor ?? undefined,
})
const rows = computed(() => list.data.value?.pages.flatMap((p) => p.items) ?? [])

const { data: tags } = useQuery({ queryKey: ['tags'], queryFn: () => tagsApi.list() })
const tagOptions = computed(() => (tags.value ?? []).map((t) => ({ value: t.id, label: t.name })))
const ufOptions = UFS.map((uf) => ({ value: uf, label: uf }))

const columns = [
  { key: 'name', label: 'Empresa', sortKey: 'name' },
  { key: 'segment', label: 'Segmento' },
  { key: 'city', label: 'Cidade' },
  { key: 'phone', label: 'Telefone' },
  { key: 'contacts_count', label: 'Contatos', class: 'text-right' },
  { key: 'tags', label: 'Tags' },
  { key: 'created_at', label: 'Criada', sortKey: 'created_at', class: 'hidden xl:table-cell' },
]

const openId = computed(() => route.query.id ?? null)
const openRow = (row) => router.replace({ query: { ...route.query, id: row.id } })
function closePanel() {
  const { id: _id, ...rest } = route.query
  router.replace({ query: rest })
}

const selected = ref([])
const bulkTags = ref([])
const bulk = useMutation({
  mutationFn: (body) => companiesApi.bulk({ ids: selected.value, ...body }),
  onSuccess: (res, body) => {
    const ids = [...selected.value]
    qc.invalidateQueries({ queryKey: ['companies'] })
    qc.invalidateQueries({ queryKey: ['tags'] })
    if (body.action === 'delete') {
      toast.info(`${res.affected} empresa(s) excluída(s)`, {
        action: {
          label: 'Desfazer',
          onClick: () =>
            companiesApi
              .bulk({ ids, action: 'restore' })
              .then(() => qc.invalidateQueries({ queryKey: ['companies'] })),
        },
      })
    } else toast.success(`${res.affected} empresa(s) atualizada(s)`)
    selected.value = []
    bulkTags.value = []
  },
  onError: (err) => toast.error(errorMessage(err)),
})
watch(bulkTags, (ids) => ids.length && bulk.mutate({ action: 'add_tags', tag_ids: ids }))

async function bulkDelete() {
  const ok = await confirm({
    title: `Excluir ${selected.value.length} empresa(s)?`,
    message: 'Elas vão para a lixeira. Os contatos continuam cadastrados.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) bulk.mutate({ action: 'delete' })
}

function exportCsv() {
  const { sort: _s, ...params } = filters.value
  window.location.href = companiesApi.exportUrl(params)
}

const importOpen = ref(false)
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Empresas</h1>
        <p class="mt-1 text-sm text-muted">Clientes, prospects e parceiros com CNPJ e contatos.</p>
      </div>
      <div class="flex flex-wrap gap-2">
        <BaseButton variant="ghost" size="sm" @click="router.push('/empresas/duplicadas')">
          <Copy class="size-4" aria-hidden="true" /> Duplicadas
        </BaseButton>
        <BaseButton variant="secondary" size="sm" @click="importOpen = true">
          <Upload class="size-4" aria-hidden="true" /> Importar
        </BaseButton>
        <BaseButton variant="secondary" size="sm" @click="exportCsv">
          <Download class="size-4" aria-hidden="true" /> Exportar
        </BaseButton>
        <BaseButton size="sm" @click="ui.openCreate('company')">
          <Plus class="size-4" aria-hidden="true" /> Nova empresa
        </BaseButton>
      </div>
    </header>

    <div class="mb-4 flex flex-wrap items-center gap-2">
      <label class="relative min-w-[220px] flex-1 sm:max-w-sm">
        <span class="sr-only">Buscar empresas</span>
        <Search
          class="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle"
          aria-hidden="true"
        />
        <input
          v-model="search"
          type="search"
          placeholder="Nome, CNPJ, cidade, segmento…"
          class="h-9 w-full rounded-md border border-border bg-bg pl-9 pr-3 text-sm font-light placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
        />
      </label>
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
        :model-value="filters.state || null"
        size="sm"
        class="w-28"
        placeholder="UF"
        aria-label="Filtrar por UF"
        :options="ufOptions"
        @update:model-value="(v) => setFilters({ state: v })"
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
          storage-key="companies"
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
      aria-label="Lista de empresas"
      @update:sort="(sort) => setFilters({ sort })"
      @load-more="list.fetchNextPage()"
      @row-click="openRow"
    >
      <template #cell-name="{ row }">
        <div class="flex items-center gap-3">
          <UserAvatar :name="row.name" size="sm" square />
          <div class="min-w-0">
            <p class="truncate font-normal text-fg">{{ row.name }}</p>
            <p v-if="row.cnpj" class="truncate text-xs tabular-nums text-muted">
              {{ formatCnpj(row.cnpj) }}
            </p>
          </div>
        </div>
      </template>
      <template #cell-segment="{ row }">
        <button
          v-if="row.segment"
          type="button"
          class="text-muted hover:text-brand"
          :title="`Filtrar por ${row.segment}`"
          @click.stop="setFilters({ segment: row.segment })"
        >
          {{ row.segment }}
        </button>
      </template>
      <template #cell-city="{ row }">
        <span class="text-muted">{{ [row.city, row.state].filter(Boolean).join(' - ') }}</span>
      </template>
      <template #cell-phone="{ row }">
        <span class="whitespace-nowrap">{{ row.phone ? formatPhone(row.phone) : '' }}</span>
      </template>
      <template #cell-contacts_count="{ row }">
        <span class="tabular-nums text-muted">{{ row.contacts_count || '' }}</span>
      </template>
      <template #cell-tags="{ row }">
        <div class="flex max-w-[220px] flex-wrap gap-1">
          <TagBadge v-for="tag in row.tags.slice(0, 3)" :key="tag.id" :tag="tag" />
        </div>
      </template>
      <template #cell-created_at="{ row }">
        <span class="whitespace-nowrap text-muted">{{ timeAgo(row.created_at) }}</span>
      </template>
      <template #empty>
        <EmptyState
          :icon="Building2"
          :title="active ? 'Nenhuma empresa com esses filtros' : 'Nenhuma empresa ainda'"
          :description="
            active ? 'Tente outros filtros.' : 'Cadastre a primeira empresa ou importe um CSV.'
          "
        >
          <BaseButton v-if="!active" size="sm" @click="ui.openCreate('company')">
            <Plus class="size-4" aria-hidden="true" /> Nova empresa
          </BaseButton>
        </EmptyState>
      </template>
    </DataTable>

    <BulkBar :count="selected.length" @clear="selected = []">
      <TagPicker v-model="bulkTags" label="Adicionar tag" />
      <BaseButton variant="ghost" size="sm" class="text-danger-fg" @click="bulkDelete">
        Excluir
      </BaseButton>
    </BulkBar>

    <SlideOver :open="Boolean(openId)" title="Empresa" @close="closePanel">
      <template #actions>
        <RouterLink
          v-if="openId"
          :to="`/empresas/${openId}`"
          class="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[13px] text-muted hover:bg-surface-muted hover:text-fg"
        >
          <ExternalLink class="size-3.5" aria-hidden="true" /> Abrir página
        </RouterLink>
      </template>
      <CompanyDetail v-if="openId" :id="openId" compact @deleted="closePanel" />
    </SlideOver>

    <ImportDialog :open="importOpen" entity="companies" @close="importOpen = false" />
  </div>
</template>
