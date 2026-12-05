<script setup>
/**
 * Buscar leads: pedido em linguagem natural → IA entende → fonte → filtros → nota da IA.
 * Duas fontes (ADR-063):
 *  - Base de CNPJ (grátis): cópia local da base da Receita; "Cadastrar em Empresas" cria só a
 *    empresa, SEM tag e sem contato, para não disparar nenhuma automação.
 *  - Google Maps (pago): importar cria contato + tarefa, como antes.
 * Nada é enviado aos leads: a "primeira mensagem" é só sugestão.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import {
  Building2,
  Copy,
  Database,
  ExternalLink,
  MapPin,
  RefreshCw,
  Search,
  Sparkles,
  X,
} from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useCopy } from '@/composables/useCopy'
import { useToast } from '@/composables/useToast'
import { leadsApi } from '@/lib/crm'
import {
  errorMessage,
  formatCnpj,
  formatDate,
  formatDateTime,
  formatPhone,
  whatsappLink,
} from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const EXAMPLES = {
  cnpj: [
    'Clínicas médicas em Patos de Minas',
    'Dentistas em Patos de Minas com celular',
    'Academias abertas no último ano em Patos de Minas',
    'Restaurantes em Patos de Minas com e-mail, sem contador',
  ],
  places: [
    'Clínicas de estética em Patos de Minas sem site',
    'Academias em Patos de Minas com poucas avaliações no Google',
    'Restaurantes em Patos de Minas sem site e com WhatsApp',
    'Escritórios de contabilidade em Patos de Minas',
  ],
}

// Sinais calculados no servidor a partir dos dados da Receita (cnpj.py).
// "celular_9" não vira selo: a Receita guarda só 8 dígitos, então quase todo celular ganha o 9.
const SIGNALS = {
  celular: { label: 'Celular', tone: 'success', hint: 'Telefone de celular (provável WhatsApp)' },
  email_contador: {
    label: 'E-mail de contador',
    tone: 'warning',
    hint: 'O e-mail parece de escritório de contabilidade',
  },
  contato_compartilhado: {
    label: 'Contato compartilhado',
    tone: 'warning',
    hint: 'O mesmo telefone ou e-mail aparece em 3+ empresas da cidade (contador?)',
  },
  ddd_de_fora: { label: 'DDD de fora', tone: 'neutral', hint: 'DDD diferente do da cidade' },
  aberta_recente: { label: 'Aberta há < 1 ano', tone: 'info', hint: 'Empresa nova' },
  mei: { label: 'MEI', tone: 'neutral', hint: 'Microempreendedor individual' },
  filial: { label: 'Filial', tone: 'neutral', hint: 'Não é a matriz' },
}
const SIZE = { mei: 'MEI', me: 'ME', epp: 'EPP', demais: 'Demais portes' }
const PAGE = 100

const toast = useToast()
const copy = useCopy()
const qc = useQueryClient()
const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')
const status = useQuery({
  queryKey: ['leads', 'status'],
  queryFn: leadsApi.status,
  // Enquanto o worker baixa/monta a base, atualiza o andamento a cada 5 s.
  refetchInterval: (q) => (q.state.data?.cnpj?.sync_status === 'running' ? 5000 : false),
})
const history = useQuery({ queryKey: ['leads', 'searches'], queryFn: leadsApi.searches })
const cnpjBase = computed(() => status.data.value?.cnpj ?? null)

// Fonte escolhida: sem chave do Google, a base de CNPJ é o padrão.
const source = ref(null)
watch(
  () => status.data.value,
  (st) => {
    if (st && source.value === null) source.value = st.places_configured ? 'places' : 'cnpj'
  },
  { immediate: true },
)
const missing = computed(() => {
  const st = status.data.value
  if (!st) return []
  const out = []
  if (!st.ai_configured) out.push('ANTHROPIC_API_KEY')
  if (source.value === 'places' && !st.places_configured) out.push('GOOGLE_PLACES_API_KEY')
  return out
})
const ready = computed(() => {
  const st = status.data.value
  if (!st?.ai_configured) return false
  return source.value === 'cnpj' ? !!st.cnpj?.ready : !!st.places_configured
})

const syncing = useMutation({
  mutationFn: leadsApi.syncCnpj,
  onSuccess: () => {
    toast.success('Download da base de CNPJ iniciado no servidor.')
    qc.invalidateQueries({ queryKey: ['leads', 'status'] })
  },
  onError: (err) => toast.error(errorMessage(err)),
})
// Avisa quando a montagem termina (o status para de "running").
watch(
  () => cnpjBase.value?.sync_status,
  (now, before) => {
    if (before === 'running' && now === 'ready') toast.success('Base de CNPJ pronta para buscar.')
    if (before === 'running' && now === 'error') toast.error('A atualização da base falhou.')
  },
)

const prompt = ref('')
const qualify = ref(true)
const current = ref(null) // busca aberta (com resultados)
const selected = ref(new Set())
const createOpp = ref(false)
const openMsg = ref(null)

const search = useMutation({
  mutationFn: () =>
    leadsApi.search({ prompt: prompt.value.trim(), qualify: qualify.value, source: source.value }),
  onSuccess: (data) => {
    setCurrent(data)
    qc.invalidateQueries({ queryKey: ['leads'] })
    if (!data.results.length) toast.info('Nenhuma empresa passou nos filtros.')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
function setCurrent(data) {
  const sameSearch = current.value?.id === data.id
  current.value = data
  selected.value = new Set()
  if (!sameSearch) {
    quick.value = { celular: false, telefone: false, email: false, semContador: false, q: '' }
    shown.value = PAGE
  }
}
async function openSearch(id) {
  try {
    setCurrent(await leadsApi.search_(id))
  } catch (err) {
    toast.error(errorMessage(err))
  }
}

const results = computed(() => current.value?.results ?? [])
const isCnpj = computed(() => current.value?.source === 'cnpj')

// Filtros rápidos (só no navegador) para a lista da base de CNPJ, que pode ter centenas de linhas.
const quick = ref({ celular: false, telefone: false, email: false, semContador: false, q: '' })
const shown = ref(PAGE)
const fold = (v) =>
  (v ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
const filtered = computed(() => {
  if (!isCnpj.value) return results.value
  const f = quick.value
  const q = fold(f.q.trim())
  const digits = f.q.replace(/\D/g, '')
  return results.value.filter((r) => {
    const sig = r.signals ?? []
    if (f.celular && !sig.includes('celular')) return false
    if (f.telefone && !(r.phone || r.phone2)) return false
    if (f.email && !r.email) return false
    if (f.semContador && (sig.includes('email_contador') || sig.includes('contato_compartilhado')))
      return false
    if (!q) return true
    const hay = fold([r.name, r.legal_name, r.address, r.cnae_label, r.email].join(' '))
    return hay.includes(q) || (digits.length >= 4 && (r.cnpj ?? '').includes(digits))
  })
})
const visible = computed(() =>
  isCnpj.value ? filtered.value.slice(0, shown.value) : results.value,
)
// Google: só dá para importar quem tem telefone (vira contato). CNPJ: qualquer empresa nova.
const selectable = computed(() =>
  visible.value.filter((r) => r.status === 'new' && (isCnpj.value || r.phone)),
)
const allSelected = computed(
  () => selectable.value.length > 0 && selectable.value.every((r) => selected.value.has(r.id)),
)
const cnaes = computed(() => current.value?.criteria?.cnaes_resolvidos ?? [])
function toggle(id) {
  const s = new Set(selected.value)
  s.has(id) ? s.delete(id) : s.add(id)
  selected.value = s
}
function toggleAll() {
  const s = new Set(selected.value)
  for (const r of selectable.value) allSelected.value ? s.delete(r.id) : s.add(r.id)
  selected.value = s
}

const importing = useMutation({
  mutationFn: () =>
    leadsApi.import({ result_ids: [...selected.value], create_opportunity: createOpp.value }),
  onSuccess: async (res) => {
    toast.success(
      `${res.imported} lead(s) importado(s)` + (res.skipped ? ` · ${res.skipped} ignorado(s)` : ''),
    )
    await openSearch(current.value.id)
    qc.invalidateQueries({ queryKey: ['contacts'] })
  },
  onError: (err) => toast.error(errorMessage(err)),
})
const importingCompanies = useMutation({
  mutationFn: () => leadsApi.importCompanies({ result_ids: [...selected.value] }),
  onSuccess: async (res) => {
    const parts = [`${res.imported} empresa(s) cadastrada(s)`]
    if (res.existing) parts.push(`${res.existing} já existia(m) e foi(ram) vinculada(s)`)
    if (res.skipped) parts.push(`${res.skipped} ignorada(s)`)
    toast.success(parts.join(' · '))
    await openSearch(current.value.id)
    qc.invalidateQueries({ queryKey: ['companies'] })
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function discard(r) {
  try {
    await leadsApi.updateResult(r.id, r.status === 'discarded' ? 'new' : 'discarded')
    await openSearch(current.value.id)
  } catch (err) {
    toast.error(errorMessage(err))
  }
}

const scoreTone = (s) =>
  s == null ? 'neutral' : s >= 70 ? 'success' : s >= 40 ? 'warning' : 'neutral'
const usd = (v) => `US$ ${Number(v ?? 0).toFixed(2)}`
const thousands = (n) => Number(n ?? 0).toLocaleString('pt-BR')
const sourceLabel = (src) => (src === 'cnpj' ? 'CNPJ' : 'Google')
</script>

<template>
  <div class="page">
    <header class="mb-6">
      <h1 class="page-title">Buscar leads</h1>
      <p class="mt-1 max-w-2xl text-sm text-muted">
        Peça em linguagem natural. A IA entende o pedido, busca na fonte escolhida, filtra e dá uma
        nota para cada empresa. Nada é enviado: você escolhe quem entra no CRM.
      </p>
    </header>

    <p
      v-if="missing.length"
      class="mb-6 rounded-md bg-warning-soft px-3 py-2 text-sm text-warning-fg"
      role="alert"
    >
      Falta configurar no servidor:
      <template v-for="(key, i) in missing" :key="key"
        ><template v-if="i"> e </template><code>{{ key }}</code></template
      >. Veja <code>docs/leads.md</code>.
    </p>

    <div class="grid gap-6 lg:grid-cols-[1fr_260px]">
      <div class="min-w-0 space-y-6">
        <form
          class="card space-y-3 p-4"
          @submit.prevent="ready && prompt.trim().length >= 5 && search.mutate()"
        >
          <fieldset>
            <legend class="mb-2 text-sm font-medium">Onde buscar</legend>
            <div class="inline-flex rounded-md border border-border p-0.5" role="radiogroup">
              <button
                v-for="opt in [
                  { value: 'cnpj', label: 'Base de CNPJ (grátis)', icon: Database },
                  { value: 'places', label: 'Google Maps', icon: MapPin },
                ]"
                :key="opt.value"
                type="button"
                role="radio"
                :aria-checked="source === opt.value"
                class="inline-flex items-center gap-1.5 rounded px-3 py-1.5 text-sm transition-colors duration-fast"
                :class="
                  source === opt.value ? 'bg-brand-soft text-brand-fg' : 'text-muted hover:text-fg'
                "
                @click="source = opt.value"
              >
                <component :is="opt.icon" class="size-4" aria-hidden="true" />
                {{ opt.label }}
              </button>
            </div>
            <p class="mt-1.5 text-xs text-muted">
              <template v-if="source === 'cnpj'">
                Empresas ativas da Receita Federal (telefone, e-mail, CNAE, porte, abertura). Sem
                custo de busca; a IA só interpreta o pedido e dá as notas.
                <strong class="font-medium">Cadastra em Empresas, sem tag</strong>: nenhuma
                automação é disparada.
              </template>
              <template v-else>
                Google Maps (pago por chamada): avaliações, site e Instagram. Importar cria contato
                e tarefa.
              </template>
            </p>
          </fieldset>

          <label for="lead-prompt" class="block text-sm font-medium">O que você procura?</label>
          <textarea
            id="lead-prompt"
            v-model="prompt"
            rows="3"
            maxlength="500"
            class="w-full rounded-md border border-border px-3 py-2 text-[15px] focus:border-brand focus:outline-none"
            :placeholder="
              source === 'cnpj'
                ? 'Ex.: clínicas médicas em Patos de Minas com celular'
                : 'Ex.: clínicas de estética em Patos de Minas que não têm site'
            "
          />
          <div class="flex flex-wrap gap-2">
            <button
              v-for="ex in EXAMPLES[source ?? 'cnpj']"
              :key="ex"
              type="button"
              class="rounded-full border border-border px-3 py-1 text-xs text-muted transition-colors duration-fast hover:border-border-strong hover:text-fg"
              @click="prompt = ex"
            >
              {{ ex }}
            </button>
          </div>
          <div class="flex flex-wrap items-center justify-between gap-3 pt-1">
            <BaseCheckbox v-model="qualify" label="Dar nota e sugerir a primeira mensagem (IA)" />
            <BaseButton
              type="submit"
              :disabled="!ready || prompt.trim().length < 5"
              :loading="search.isPending.value"
            >
              <Search class="size-4" aria-hidden="true" />
              Buscar
            </BaseButton>
          </div>
          <p v-if="search.isPending.value" class="text-xs text-muted">
            <template v-if="source === 'cnpj'">
              Interpretando o pedido, consultando a base da Receita e avaliando as melhores
              empresas… pode levar até um minuto.
            </template>
            <template v-else>
              Interpretando o pedido, buscando no Google e avaliando as empresas… pode levar até um
              minuto.
            </template>
          </p>
        </form>

        <section v-if="current" aria-labelledby="results-title">
          <div class="mb-3 flex flex-wrap items-end justify-between gap-3">
            <div class="min-w-0">
              <h2 id="results-title" class="text-[15px] font-normal">
                {{ current.results_count }} empresa(s)
                <span class="text-muted">de {{ current.found }} encontradas</span>
              </h2>
              <p class="text-xs text-muted">
                “{{ current.prompt }}” · {{ current.criteria.consulta }}
                <template v-if="isCnpj && current.criteria.competencia">
                  · base {{ current.criteria.competencia }}</template
                >
                · custo {{ usd(current.cost_usd) }}
              </p>
              <details v-if="cnaes.length" class="mt-1 text-xs text-muted">
                <summary class="cursor-pointer hover:text-fg">
                  {{ cnaes.length }} atividade(s) (CNAE) consideradas
                </summary>
                <ul class="mt-1 max-h-40 space-y-0.5 overflow-y-auto">
                  <li v-for="c in cnaes" :key="c.codigo">
                    <code>{{ c.codigo }}</code> {{ c.descricao }}
                  </li>
                </ul>
              </details>
            </div>
            <div v-if="selectable.length || selected.size" class="flex items-center gap-3">
              <BaseButton
                v-if="isCnpj"
                :disabled="!selected.size"
                :loading="importingCompanies.isPending.value"
                @click="importingCompanies.mutate()"
              >
                <Building2 class="size-4" aria-hidden="true" />
                Cadastrar {{ selected.size || '' }} em Empresas
              </BaseButton>
              <template v-else>
                <BaseCheckbox v-model="createOpp" label="Criar oportunidade" />
                <BaseButton
                  :disabled="!selected.size"
                  :loading="importing.isPending.value"
                  @click="importing.mutate()"
                >
                  Importar {{ selected.size || '' }} selecionado(s)
                </BaseButton>
              </template>
            </div>
          </div>

          <div
            v-if="isCnpj && results.length"
            class="mb-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm"
          >
            <input
              v-model="quick.q"
              type="search"
              aria-label="Filtrar resultados"
              placeholder="Filtrar por nome, CNPJ, bairro…"
              class="w-full rounded-md border border-border px-3 py-1.5 text-sm focus:border-brand focus:outline-none sm:w-64"
              @input="shown = PAGE"
            />
            <BaseCheckbox v-model="quick.celular" label="Com celular" />
            <BaseCheckbox v-model="quick.telefone" label="Com telefone" />
            <BaseCheckbox v-model="quick.email" label="Com e-mail" />
            <BaseCheckbox v-model="quick.semContador" label="Ocultar contato de contador" />
            <span class="text-xs text-muted">{{ filtered.length }} na lista</span>
          </div>

          <div v-if="!results.length" class="card">
            <EmptyState
              :icon="Sparkles"
              title="Nenhuma empresa passou nos filtros"
              :description="
                isCnpj
                  ? 'Tente um pedido mais amplo (outra atividade ou cidade, menos filtros).'
                  : 'Tente um pedido mais amplo (outra cidade, sem o filtro de site).'
              "
            />
          </div>

          <!-- Base de CNPJ -->
          <div v-else-if="isCnpj" class="card overflow-x-auto">
            <table class="w-full min-w-[900px] text-sm">
              <thead class="border-b border-border text-left text-xs text-muted">
                <tr>
                  <th class="w-10 px-3 py-2.5">
                    <BaseCheckbox
                      :model-value="allSelected"
                      :disabled="!selectable.length"
                      aria-label="Selecionar todos da lista"
                      @update:model-value="toggleAll"
                    />
                  </th>
                  <th class="px-3 py-2.5 font-normal">Empresa</th>
                  <th class="px-3 py-2.5 font-normal">Contato</th>
                  <th class="px-3 py-2.5 font-normal">Porte · abertura</th>
                  <th class="px-3 py-2.5 font-normal">Nota IA</th>
                  <th class="px-3 py-2.5" />
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <template v-for="r in visible" :key="r.id">
                  <tr :class="r.status === 'discarded' && 'opacity-50'">
                    <td class="px-3 py-3 align-top">
                      <BaseCheckbox
                        v-if="r.status === 'new'"
                        :model-value="selected.has(r.id)"
                        :aria-label="`Selecionar ${r.name}`"
                        @update:model-value="toggle(r.id)"
                      />
                    </td>
                    <td class="max-w-sm px-3 py-3 align-top">
                      <p class="flex flex-wrap items-center gap-2">
                        {{ r.name }}
                        <StatusBadge v-if="r.status === 'imported'" tone="success"
                          >Cadastrada</StatusBadge
                        >
                        <StatusBadge v-else-if="r.existing_company_id" tone="info"
                          >Já está em Empresas</StatusBadge
                        >
                      </p>
                      <p v-if="r.legal_name && r.legal_name !== r.name" class="text-xs text-muted">
                        {{ r.legal_name }}
                      </p>
                      <p class="text-xs text-muted">
                        <span class="tabular-nums">{{ formatCnpj(r.cnpj) }}</span>
                        <template v-if="r.cnae_label"> · {{ r.cnae_label }}</template>
                      </p>
                      <p v-if="r.address" class="text-xs text-muted">{{ r.address }}</p>
                      <p
                        v-if="r.signals?.some((k) => SIGNALS[k])"
                        class="mt-1 flex flex-wrap gap-1"
                      >
                        <StatusBadge
                          v-for="k in r.signals.filter((k) => SIGNALS[k])"
                          :key="k"
                          :tone="SIGNALS[k].tone"
                          :title="SIGNALS[k].hint"
                          >{{ SIGNALS[k].label }}</StatusBadge
                        >
                      </p>
                    </td>
                    <td class="px-3 py-3 align-top text-xs">
                      <p
                        v-for="(ph, i) in [r.phone, r.phone2].filter(Boolean)"
                        :key="ph"
                        class="whitespace-nowrap text-sm"
                      >
                        <span
                          :title="
                            r.signals?.includes('celular_9')
                              ? 'A Receita guarda só 8 dígitos: o 9 do celular foi incluído'
                              : undefined
                          "
                          >{{ formatPhone(ph) }}</span
                        >
                        <a
                          v-if="i === 0 ? r.is_mobile : ph.length === 14"
                          :href="whatsappLink(ph)"
                          target="_blank"
                          rel="noopener"
                          class="ml-1 text-xs text-success-fg hover:underline"
                          >WhatsApp</a
                        >
                      </p>
                      <p v-if="!r.phone && !r.phone2" class="text-muted">Sem telefone</p>
                      <a
                        v-if="r.email"
                        :href="`mailto:${r.email}`"
                        class="block max-w-[220px] truncate text-muted hover:text-fg hover:underline"
                        :title="r.email"
                        >{{ r.email }}</a
                      >
                    </td>
                    <td class="whitespace-nowrap px-3 py-3 align-top text-xs text-muted">
                      <p>{{ SIZE[r.size] ?? '—' }}</p>
                      <p v-if="r.opened_on">desde {{ formatDate(r.opened_on) }}</p>
                    </td>
                    <td class="px-3 py-3 align-top">
                      <StatusBadge v-if="r.score != null" :tone="scoreTone(r.score)">{{
                        r.score
                      }}</StatusBadge>
                      <p v-if="r.reason" class="mt-1 max-w-xs text-xs text-muted">{{ r.reason }}</p>
                      <button
                        v-if="r.first_message"
                        type="button"
                        class="mt-1 text-xs text-brand-fg hover:underline"
                        :aria-expanded="openMsg === r.id"
                        @click="openMsg = openMsg === r.id ? null : r.id"
                      >
                        {{ openMsg === r.id ? 'Ocultar mensagem' : 'Ver mensagem sugerida' }}
                      </button>
                    </td>
                    <td class="whitespace-nowrap px-3 py-3 text-right align-top">
                      <RouterLink
                        v-if="r.company_id || r.existing_company_id"
                        :to="`/empresas/${r.company_id || r.existing_company_id}`"
                        class="text-xs text-brand-fg hover:underline"
                        >Abrir empresa</RouterLink
                      >
                      <button
                        v-if="r.status !== 'imported'"
                        type="button"
                        class="ml-1 rounded-md p-1.5 text-muted hover:bg-surface-muted hover:text-fg"
                        :aria-label="
                          r.status === 'discarded' ? `Reativar ${r.name}` : `Descartar ${r.name}`
                        "
                        @click="discard(r)"
                      >
                        <X class="size-4" aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                  <tr v-if="openMsg === r.id">
                    <td />
                    <td colspan="5" class="px-3 pb-3">
                      <div class="flex items-start gap-2 rounded-md bg-surface px-3 py-2 text-sm">
                        <p class="flex-1 whitespace-pre-wrap">{{ r.first_message }}</p>
                        <button
                          type="button"
                          class="rounded p-1 text-muted hover:text-fg"
                          aria-label="Copiar mensagem"
                          @click="copy(r.first_message, 'Mensagem copiada')"
                        >
                          <Copy class="size-4" aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
            <p v-if="!filtered.length" class="px-3 py-6 text-center text-sm text-muted">
              Nenhuma empresa com esses filtros.
            </p>
            <div
              v-if="filtered.length > shown"
              class="flex justify-center border-t border-border p-3"
            >
              <BaseButton variant="ghost" @click="shown += PAGE">
                Mostrar mais {{ Math.min(PAGE, filtered.length - shown) }} de
                {{ filtered.length - shown }}
              </BaseButton>
            </div>
          </div>

          <!-- Google Maps -->
          <div v-else class="card overflow-x-auto">
            <table class="w-full min-w-[820px] text-sm">
              <thead class="border-b border-border text-left text-xs text-muted">
                <tr>
                  <th class="w-10 px-3 py-2.5">
                    <BaseCheckbox
                      :model-value="allSelected"
                      aria-label="Selecionar todos"
                      @update:model-value="toggleAll"
                    />
                  </th>
                  <th class="px-3 py-2.5 font-normal">Empresa</th>
                  <th class="px-3 py-2.5 font-normal">Contato</th>
                  <th class="px-3 py-2.5 font-normal">Google</th>
                  <th class="px-3 py-2.5 font-normal">Nota IA</th>
                  <th class="px-3 py-2.5" />
                </tr>
              </thead>
              <tbody class="divide-y divide-border">
                <template v-for="r in results" :key="r.id">
                  <tr :class="r.status === 'discarded' && 'opacity-50'">
                    <td class="px-3 py-3 align-top">
                      <BaseCheckbox
                        v-if="r.status === 'new' && r.phone"
                        :model-value="selected.has(r.id)"
                        :aria-label="`Selecionar ${r.name}`"
                        @update:model-value="toggle(r.id)"
                      />
                    </td>
                    <td class="px-3 py-3 align-top">
                      <p class="flex flex-wrap items-center gap-2">
                        {{ r.name }}
                        <StatusBadge v-if="r.status === 'imported'" tone="success"
                          >Importado</StatusBadge
                        >
                        <StatusBadge v-else-if="r.existing_contact_id" tone="info"
                          >Já é contato</StatusBadge
                        >
                      </p>
                      <p class="text-xs text-muted">{{ r.address }}</p>
                      <p class="mt-0.5 text-xs">
                        <a
                          v-if="r.has_own_site"
                          :href="r.website"
                          target="_blank"
                          rel="noopener"
                          class="text-brand-fg hover:underline"
                          >Site próprio</a
                        >
                        <span v-else class="text-warning-fg">Sem site próprio</span>
                        <template v-if="r.instagram">
                          ·
                          <a
                            :href="r.instagram"
                            target="_blank"
                            rel="noopener"
                            class="hover:underline"
                            >Instagram</a
                          >
                        </template>
                      </p>
                    </td>
                    <td class="whitespace-nowrap px-3 py-3 align-top">
                      <template v-if="r.phone">
                        {{ formatPhone(r.phone) }}
                        <a
                          v-if="r.is_mobile"
                          :href="whatsappLink(r.phone)"
                          target="_blank"
                          rel="noopener"
                          class="ml-1 text-xs text-success-fg hover:underline"
                          >WhatsApp</a
                        >
                      </template>
                      <span v-else class="text-muted">Sem telefone</span>
                    </td>
                    <td class="whitespace-nowrap px-3 py-3 align-top text-xs text-muted">
                      <template v-if="r.rating">★ {{ r.rating }} ({{ r.reviews ?? 0 }})</template>
                      <a
                        v-if="r.maps_url"
                        :href="r.maps_url"
                        target="_blank"
                        rel="noopener"
                        class="ml-1 inline-flex items-center gap-0.5 hover:text-fg"
                        :aria-label="`Abrir ${r.name} no Google Maps`"
                      >
                        <ExternalLink class="size-3.5" aria-hidden="true" />
                      </a>
                    </td>
                    <td class="px-3 py-3 align-top">
                      <StatusBadge v-if="r.score != null" :tone="scoreTone(r.score)">{{
                        r.score
                      }}</StatusBadge>
                      <p v-if="r.reason" class="mt-1 max-w-xs text-xs text-muted">{{ r.reason }}</p>
                      <button
                        v-if="r.first_message"
                        type="button"
                        class="mt-1 text-xs text-brand-fg hover:underline"
                        :aria-expanded="openMsg === r.id"
                        @click="openMsg = openMsg === r.id ? null : r.id"
                      >
                        {{ openMsg === r.id ? 'Ocultar mensagem' : 'Ver mensagem sugerida' }}
                      </button>
                    </td>
                    <td class="px-3 py-3 text-right align-top">
                      <RouterLink
                        v-if="r.contact_id"
                        :to="`/contatos/${r.contact_id}`"
                        class="text-xs text-brand-fg hover:underline"
                        >Abrir contato</RouterLink
                      >
                      <button
                        v-else-if="r.status !== 'imported'"
                        type="button"
                        class="rounded-md p-1.5 text-muted hover:bg-surface-muted hover:text-fg"
                        :aria-label="
                          r.status === 'discarded' ? `Reativar ${r.name}` : `Descartar ${r.name}`
                        "
                        @click="discard(r)"
                      >
                        <X class="size-4" aria-hidden="true" />
                      </button>
                    </td>
                  </tr>
                  <tr v-if="openMsg === r.id">
                    <td />
                    <td colspan="5" class="px-3 pb-3">
                      <div class="flex items-start gap-2 rounded-md bg-surface px-3 py-2 text-sm">
                        <p class="flex-1 whitespace-pre-wrap">{{ r.first_message }}</p>
                        <button
                          type="button"
                          class="rounded p-1 text-muted hover:text-fg"
                          aria-label="Copiar mensagem"
                          @click="copy(r.first_message, 'Mensagem copiada')"
                        >
                          <Copy class="size-4" aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </tr>
                </template>
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <aside class="space-y-4" aria-label="Base de CNPJ e histórico de buscas">
        <div v-if="cnpjBase" class="card space-y-2 p-4 text-sm">
          <h2 class="flex items-center gap-1.5 text-sm font-medium">
            <Database class="size-4 text-muted" aria-hidden="true" />
            Base de CNPJ
          </h2>
          <template v-if="cnpjBase.sync_status === 'running'">
            <p class="text-xs text-muted">{{ cnpjBase.step || 'Preparando…' }}</p>
            <div
              class="h-1.5 overflow-hidden rounded-full bg-surface-muted"
              role="progressbar"
              :aria-valuenow="cnpjBase.progress ?? 0"
              aria-valuemin="0"
              aria-valuemax="100"
              aria-label="Andamento do download da base"
            >
              <div
                class="h-full bg-brand transition-[width] duration-base"
                :style="{ width: `${cnpjBase.progress ?? 0}%` }"
              />
            </div>
            <p class="text-xs text-muted">
              Roda no servidor; pode fechar a página. Leva uns 15–20 minutos.
            </p>
          </template>
          <template v-else-if="cnpjBase.ready">
            <p class="text-xs text-muted">
              Competência <strong class="font-medium text-fg">{{ cnpjBase.competencia }}</strong> ·
              {{ thousands(cnpjBase.rows) }} empresas ativas
            </p>
            <p v-if="cnpjBase.built_at" class="text-xs text-muted">
              Atualizada em {{ formatDateTime(cnpjBase.built_at) }}
              <template v-if="cnpjBase.auto_update"> · confere todo dia se saiu nova</template>
            </p>
          </template>
          <p v-else class="text-xs text-muted">
            Ainda não baixada. O download (~4,5 GB) é feito uma vez pelo servidor; depois a base é
            atualizada sozinha todo mês.
          </p>
          <p
            v-if="cnpjBase.sync_status === 'error' && cnpjBase.error"
            class="rounded bg-danger-soft px-2 py-1 text-xs text-danger-fg"
            role="alert"
          >
            {{ cnpjBase.error }}
          </p>
          <BaseButton
            v-if="isAdmin && cnpjBase.sync_status !== 'running'"
            :variant="cnpjBase.ready ? 'secondary' : 'primary'"
            size="sm"
            :loading="syncing.isPending.value"
            @click="syncing.mutate()"
          >
            <RefreshCw class="size-4" aria-hidden="true" />
            {{ cnpjBase.ready ? 'Verificar atualização' : 'Baixar base de CNPJ' }}
          </BaseButton>
          <p v-else-if="!cnpjBase.ready && !isAdmin" class="text-xs text-muted">
            Peça a um administrador para baixar a base.
          </p>
        </div>
        <div v-if="status.data.value" class="card p-4 text-sm">
          <p class="text-xs text-muted">Gasto no mês</p>
          <p class="text-lg font-light">
            {{ usd(status.data.value.month_cost_usd) }}
            <span v-if="status.data.value.monthly_budget_usd" class="text-sm text-muted">
              / {{ usd(status.data.value.monthly_budget_usd) }}
            </span>
          </p>
        </div>
        <div class="card p-4">
          <h2 class="mb-2 text-sm font-medium">Buscas anteriores</h2>
          <p v-if="!history.data.value?.length" class="text-xs text-muted">Nenhuma ainda.</p>
          <ul class="space-y-1">
            <li v-for="h in history.data.value ?? []" :key="h.id">
              <button
                type="button"
                class="w-full rounded-md px-2 py-1.5 text-left text-sm transition-colors duration-fast hover:bg-surface-muted"
                :class="current?.id === h.id && 'bg-brand-soft text-brand-fg'"
                @click="openSearch(h.id)"
              >
                <span class="line-clamp-2">{{ h.prompt }}</span>
                <span class="text-xs text-muted">
                  {{ sourceLabel(h.source) }} · {{ h.results_count }} resultado(s) ·
                  {{ formatDateTime(h.created_at) }}
                </span>
              </button>
            </li>
          </ul>
        </div>
      </aside>
    </div>
  </div>
</template>
