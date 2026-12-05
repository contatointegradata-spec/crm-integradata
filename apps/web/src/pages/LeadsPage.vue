<script setup>
/**
 * Buscar leads: pedido em linguagem natural → IA entende → Google Maps → filtros → nota da IA.
 * Nada é enviado aos leads: a "primeira mensagem" é só sugestão. Importar cria contato + tarefa.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Copy, ExternalLink, Search, Sparkles, X } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useCopy } from '@/composables/useCopy'
import { useToast } from '@/composables/useToast'
import { leadsApi } from '@/lib/crm'
import { errorMessage, formatDateTime, formatPhone, whatsappLink } from '@/lib/format'

const EXAMPLES = [
  'Clínicas de estética em Patos de Minas sem site',
  'Academias em Patos de Minas com poucas avaliações no Google',
  'Restaurantes em Patos de Minas sem site e com WhatsApp',
  'Escritórios de contabilidade em Patos de Minas',
]

const toast = useToast()
const copy = useCopy()
const qc = useQueryClient()
const status = useQuery({ queryKey: ['leads', 'status'], queryFn: leadsApi.status })
const history = useQuery({ queryKey: ['leads', 'searches'], queryFn: leadsApi.searches })
const ready = computed(
  () => status.data.value?.ai_configured && status.data.value?.places_configured,
)

const prompt = ref('')
const qualify = ref(true)
const current = ref(null) // busca aberta (com resultados)
const selected = ref(new Set())
const createOpp = ref(false)
const openMsg = ref(null)

const search = useMutation({
  mutationFn: () => leadsApi.search({ prompt: prompt.value.trim(), qualify: qualify.value }),
  onSuccess: (data) => {
    current.value = data
    selected.value = new Set()
    qc.invalidateQueries({ queryKey: ['leads'] })
    if (!data.results.length) toast.info('Nenhuma empresa passou nos filtros.')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
async function openSearch(id) {
  try {
    current.value = await leadsApi.search_(id)
    selected.value = new Set()
  } catch (err) {
    toast.error(errorMessage(err))
  }
}

const results = computed(() => current.value?.results ?? [])
const selectable = computed(() => results.value.filter((r) => r.status === 'new' && r.phone))
const allSelected = computed(
  () => selectable.value.length > 0 && selectable.value.every((r) => selected.value.has(r.id)),
)
function toggle(id) {
  const s = new Set(selected.value)
  s.has(id) ? s.delete(id) : s.add(id)
  selected.value = s
}
function toggleAll() {
  selected.value = allSelected.value ? new Set() : new Set(selectable.value.map((r) => r.id))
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
</script>

<template>
  <div class="page">
    <header class="mb-6">
      <h1 class="page-title">Buscar leads</h1>
      <p class="mt-1 max-w-2xl text-sm text-muted">
        Peça em linguagem natural. A IA entende o pedido, busca no Google Maps, filtra e dá uma nota
        para cada empresa. Nada é enviado: você escolhe quem importar.
      </p>
    </header>

    <p
      v-if="status.data.value && !ready"
      class="mb-6 rounded-md bg-warning-soft px-3 py-2 text-sm text-warning-fg"
      role="alert"
    >
      Falta configurar no servidor:
      <template v-if="!status.data.value.ai_configured"><code>ANTHROPIC_API_KEY</code></template>
      <template v-if="!status.data.value.ai_configured && !status.data.value.places_configured">
        e
      </template>
      <template v-if="!status.data.value.places_configured"
        ><code>GOOGLE_PLACES_API_KEY</code></template
      >. Veja <code>docs/leads.md</code>.
    </p>

    <div class="grid gap-6 lg:grid-cols-[1fr_260px]">
      <div class="min-w-0 space-y-6">
        <form
          class="card space-y-3 p-4"
          @submit.prevent="prompt.trim().length >= 5 && search.mutate()"
        >
          <label for="lead-prompt" class="text-sm font-medium">O que você procura?</label>
          <textarea
            id="lead-prompt"
            v-model="prompt"
            rows="3"
            maxlength="500"
            class="w-full rounded-md border border-border px-3 py-2 text-[15px] focus:border-brand focus:outline-none"
            placeholder="Ex.: clínicas de estética em Patos de Minas que não têm site"
          />
          <div class="flex flex-wrap gap-2">
            <button
              v-for="ex in EXAMPLES"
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
            Interpretando o pedido, buscando no Google e avaliando as empresas… pode levar até um
            minuto.
          </p>
        </form>

        <section v-if="current" aria-labelledby="results-title">
          <div class="mb-3 flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 id="results-title" class="text-[15px] font-normal">
                {{ current.results_count }} empresa(s)
                <span class="text-muted">de {{ current.found }} encontradas</span>
              </h2>
              <p class="text-xs text-muted">
                “{{ current.prompt }}” · {{ current.criteria.consulta }} · custo
                {{ usd(current.cost_usd) }}
              </p>
            </div>
            <div v-if="selectable.length" class="flex items-center gap-3">
              <BaseCheckbox v-model="createOpp" label="Criar oportunidade" />
              <BaseButton
                :disabled="!selected.size"
                :loading="importing.isPending.value"
                @click="importing.mutate()"
              >
                Importar {{ selected.size || '' }} selecionado(s)
              </BaseButton>
            </div>
          </div>

          <div v-if="!results.length" class="card">
            <EmptyState
              :icon="Sparkles"
              title="Nenhuma empresa passou nos filtros"
              description="Tente um pedido mais amplo (outra cidade, sem o filtro de site)."
            />
          </div>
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

      <aside class="space-y-4" aria-label="Histórico de buscas">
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
                  {{ h.results_count }} resultado(s) · {{ formatDateTime(h.created_at) }}
                </span>
              </button>
            </li>
          </ul>
        </div>
      </aside>
    </div>
  </div>
</template>
