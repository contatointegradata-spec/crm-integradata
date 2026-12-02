<script setup>
/**
 * Paleta de comandos (Ctrl/⌘ + K).
 * Navegação, ações e busca de registros (contatos, empresas e tarefas) na API.
 * Padrão ARIA "combobox + listbox": o foco fica no campo e as setas movem a opção ativa.
 */
import { refDebounced } from '@vueuse/core'
import { useQuery } from '@tanstack/vue-query'
import {
  Building2,
  CircleCheck,
  Copy,
  CornerDownLeft,
  Upload,
  User,
  FileSignature,
  Keyboard,
  ListChecks,
  LogOut,
  PanelLeft,
  Search,
  SquareKanban,
  UserPlus,
} from 'lucide-vue-next'
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import KbdKey from '@/components/ui/KbdKey.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { filterCommands, groupCommands } from '@/lib/commands'
import { searchApi } from '@/lib/crm'
import { NAV_PAGES } from '@/lib/navigation'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const auth = useAuthStore()
const router = useRouter()

const query = ref('')
const activeIndex = ref(0)
const input = ref(null)
const list = ref(null)
let previousFocus = null

const commands = computed(() => [
  ...NAV_PAGES.map((item) => ({
    id: `nav:${item.name}`,
    group: 'Navegar',
    label: item.label,
    icon: item.icon,
    hint: item.hotkey ? ['G', item.hotkey.toUpperCase()] : undefined,
    keywords: ['ir para', 'abrir'],
    run: () => router.push(item.path),
  })),
  {
    id: 'new:contact',
    group: 'Criar',
    label: 'Novo contato',
    icon: UserPlus,
    keywords: ['novo', 'pessoa', 'lead'],
    run: () => ui.openCreate('contact'),
  },
  {
    id: 'new:company',
    group: 'Criar',
    label: 'Nova empresa',
    icon: Building2,
    keywords: ['novo', 'cnpj'],
    run: () => ui.openCreate('company'),
  },
  {
    id: 'new:task',
    group: 'Criar',
    label: 'Nova tarefa',
    icon: ListChecks,
    keywords: ['novo', 'follow-up', 'ligação', 'reunião'],
    run: () => ui.openCreate('task'),
  },
  {
    id: 'new:opportunity',
    group: 'Criar',
    label: 'Nova oportunidade',
    icon: SquareKanban,
    keywords: ['novo', 'negócio', 'deal', 'oportunidade'],
    run: () => ui.openCreate('opportunity'),
  },
  {
    id: 'new:contract',
    group: 'Criar',
    label: 'Novo contrato',
    icon: FileSignature,
    keywords: ['novo', 'proposta'],
    run: () => ui.openCreate('contract'),
  },
  {
    id: 'go:contact-duplicates',
    group: 'Ações',
    label: 'Encontrar contatos duplicados',
    icon: Copy,
    keywords: ['mesclar', 'deduplicar'],
    run: () => router.push('/contatos/duplicados'),
  },
  {
    id: 'go:import',
    group: 'Ações',
    label: 'Importar contatos (CSV)',
    icon: Upload,
    keywords: ['planilha', 'excel'],
    run: () => router.push('/contatos'),
  },
  {
    id: 'ui:sidebar',
    group: 'Ações',
    label: ui.sidebarCollapsed ? 'Expandir menu lateral' : 'Recolher menu lateral',
    icon: PanelLeft,
    hint: ['['],
    keywords: ['sidebar'],
    run: () => ui.toggleSidebar(),
  },
  {
    id: 'ui:shortcuts',
    group: 'Ações',
    label: 'Ver atalhos de teclado',
    icon: Keyboard,
    hint: ['?'],
    keywords: ['ajuda'],
    run: () => ui.openShortcuts(),
  },
  {
    id: 'auth:logout',
    group: 'Ações',
    label: 'Sair',
    icon: LogOut,
    keywords: ['logout', 'deslogar'],
    run: async () => {
      await auth.logout().catch(() => {})
      router.push({ name: 'login' })
    },
  },
])

// Busca de registros na API (a partir de 2 letras, com debounce).
const debouncedQuery = refDebounced(query, 180)
const searchEnabled = computed(() => ui.paletteOpen && debouncedQuery.value.trim().length >= 2)
const { data: hits } = useQuery({
  queryKey: computed(() => ['search', debouncedQuery.value.trim()]),
  queryFn: () => searchApi(debouncedQuery.value.trim()),
  enabled: searchEnabled,
  staleTime: 10_000,
})

const recordCommands = computed(() => {
  if (!searchEnabled.value || !hits.value) return []
  const { contacts, companies, opportunities = [], contracts = [], tasks } = hits.value
  return [
    ...contacts.map((h) => ({
      id: `contact:${h.id}`,
      group: 'Contatos',
      label: h.title,
      detail: h.subtitle,
      icon: User,
      run: () => router.push(`/contatos/${h.id}`),
    })),
    ...companies.map((h) => ({
      id: `company:${h.id}`,
      group: 'Empresas',
      label: h.title,
      detail: h.subtitle,
      icon: Building2,
      run: () => router.push(`/empresas/${h.id}`),
    })),
    ...opportunities.map((h) => ({
      id: `opportunity:${h.id}`,
      group: 'Oportunidades',
      label: h.title,
      detail: h.subtitle,
      icon: SquareKanban,
      run: () => router.push(`/pipeline/${h.id}`),
    })),
    ...contracts.map((h) => ({
      id: `contract:${h.id}`,
      group: 'Contratos',
      label: h.title,
      icon: FileSignature,
      run: () => router.push(`/contratos/${h.id}`),
    })),
    ...tasks.map((h) => ({
      id: `task:${h.id}`,
      group: 'Tarefas',
      label: h.title,
      detail: h.subtitle,
      icon: CircleCheck,
      run: () => router.push('/tarefas?aba=open'),
    })),
  ]
})

// Registros primeiro (já vêm filtrados pela API); depois páginas e ações.
const results = computed(() => [
  ...recordCommands.value,
  ...filterCommands(commands.value, query.value),
])
const groups = computed(() => groupCommands(results.value))
const optionId = (i) => `cmd-option-${i}`

watch(query, () => (activeIndex.value = 0))

watch(
  () => ui.paletteOpen,
  async (open) => {
    if (open) {
      previousFocus = document.activeElement
      query.value = ui.paletteQuery
      activeIndex.value = 0
      await nextTick()
      input.value?.focus()
      input.value?.select()
    } else if (previousFocus instanceof HTMLElement && document.contains(previousFocus)) {
      previousFocus.focus()
    }
  },
)

function move(delta) {
  const n = results.value.length
  if (!n) return
  activeIndex.value = (activeIndex.value + delta + n) % n
  nextTick(() =>
    list.value
      ?.querySelector(`#${optionId(activeIndex.value)}`)
      ?.scrollIntoView({ block: 'nearest' }),
  )
}

function execute(cmd) {
  if (!cmd) return
  ui.closePalette()
  cmd.run()
}

function onKeydown(event) {
  switch (event.key) {
    case 'ArrowDown':
      event.preventDefault()
      move(1)
      break
    case 'ArrowUp':
      event.preventDefault()
      move(-1)
      break
    case 'Enter':
      event.preventDefault()
      execute(results.value[activeIndex.value])
      break
    case 'Escape':
      event.preventDefault()
      ui.closePalette()
      break
    case 'Tab':
      // Só existe o campo como elemento focável: mantém o foco dentro do diálogo.
      event.preventDefault()
      break
  }
}
</script>

<template>
  <Teleport to="body">
    <Transition name="fade">
      <div
        v-if="ui.paletteOpen"
        class="fixed inset-0 z-50 bg-fg/20 backdrop-blur-[2px]"
        @click="ui.closePalette()"
      />
    </Transition>
    <Transition name="pop">
      <div
        v-if="ui.paletteOpen"
        class="pointer-events-none fixed inset-0 z-50 flex items-start justify-center p-4 pt-[12vh]"
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Paleta de comandos"
          class="pointer-events-auto flex max-h-[70vh] w-full max-w-xl flex-col overflow-hidden rounded-xl border border-border bg-bg shadow-popover"
          @keydown="onKeydown"
        >
          <div class="flex items-center gap-3 border-b border-border px-4">
            <Search class="size-[18px] shrink-0 text-subtle" aria-hidden="true" />
            <input
              ref="input"
              v-model="query"
              type="text"
              role="combobox"
              aria-expanded="true"
              aria-controls="cmd-listbox"
              aria-autocomplete="list"
              :aria-activedescendant="results.length ? optionId(activeIndex) : undefined"
              placeholder="Buscar contatos, empresas, páginas e ações…"
              class="h-14 flex-1 bg-transparent text-[15px] font-light text-fg placeholder:text-subtle focus:outline-none"
              autocomplete="off"
              spellcheck="false"
            />
            <KbdKey>Esc</KbdKey>
          </div>

          <div
            id="cmd-listbox"
            ref="list"
            role="listbox"
            class="flex-1 overflow-y-auto p-2"
            aria-label="Resultados"
          >
            <div
              v-for="group in groups"
              :key="group.name"
              role="group"
              :aria-label="group.name"
              class="mb-1 last:mb-0"
            >
              <p
                class="px-2.5 pb-1 pt-2 text-[11px] font-normal uppercase tracking-wider text-subtle"
                aria-hidden="true"
              >
                {{ group.name }}
              </p>
              <div
                v-for="{ cmd, flatIndex } in group.items"
                :id="optionId(flatIndex)"
                :key="cmd.id"
                role="option"
                :aria-selected="flatIndex === activeIndex"
                class="flex cursor-pointer items-center gap-3 rounded-md px-2.5 py-2 text-sm transition-colors duration-fast"
                :class="flatIndex === activeIndex ? 'bg-surface-muted text-fg' : 'text-fg/90'"
                @mousemove="activeIndex = flatIndex"
                @click="execute(cmd)"
              >
                <component
                  :is="cmd.icon"
                  class="size-4 shrink-0"
                  :class="flatIndex === activeIndex ? 'text-brand' : 'text-muted'"
                  :stroke-width="1.7"
                  aria-hidden="true"
                />
                <span class="min-w-0 flex-1 truncate font-normal">
                  {{ cmd.label }}
                  <span v-if="cmd.detail" class="ml-1.5 text-xs font-light text-muted">
                    {{ cmd.detail }}
                  </span>
                </span>
                <StatusBadge v-if="cmd.phase" tone="neutral">Fase {{ cmd.phase }}</StatusBadge>
                <span v-if="cmd.hint" class="flex gap-1" aria-hidden="true">
                  <KbdKey v-for="k in cmd.hint" :key="k">{{ k }}</KbdKey>
                </span>
                <CornerDownLeft
                  v-if="flatIndex === activeIndex && !cmd.hint"
                  class="size-3.5 text-subtle"
                  aria-hidden="true"
                />
              </div>
            </div>

            <div v-if="!results.length" class="px-4 py-10 text-center">
              <p class="text-sm text-fg">Nada encontrado para “{{ query }}”.</p>
              <p class="mt-1 text-xs text-muted">
                Busque por nome, e-mail, telefone, CNPJ ou cidade.
              </p>
            </div>
          </div>

          <footer
            class="flex items-center gap-4 border-t border-border bg-surface px-4 py-2.5 text-[11px] text-muted"
          >
            <span class="flex items-center gap-1"
              ><KbdKey>↑</KbdKey><KbdKey>↓</KbdKey> navegar</span
            >
            <span class="flex items-center gap-1"><KbdKey>↵</KbdKey> abrir</span>
            <span class="ml-auto hidden sm:inline"
              >Busca contatos, empresas, negócios e contratos</span
            >
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
