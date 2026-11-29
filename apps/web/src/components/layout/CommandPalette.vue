<script setup>
/**
 * Paleta de comandos (Ctrl/⌘ + K).
 * Fase 0: navegação e ações. Fase 1 em diante: também busca contatos, empresas e contratos.
 * Padrão ARIA "combobox + listbox": o foco fica no campo e as setas movem a opção ativa.
 */
import {
  Building2,
  CornerDownLeft,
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
import { useToast } from '@/composables/useToast'
import { filterCommands, groupCommands } from '@/lib/commands'
import { ALL_NAV_ITEMS } from '@/lib/navigation'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const auth = useAuthStore()
const router = useRouter()
const toast = useToast()

const query = ref('')
const activeIndex = ref(0)
const input = ref(null)
const list = ref(null)
let previousFocus = null

const soon = (what, phase) => () => toast.info(`${what} chega na Fase ${phase}.`)

const commands = computed(() => [
  ...ALL_NAV_ITEMS.map((item) => ({
    id: `nav:${item.name}`,
    group: 'Navegar',
    label: item.label,
    icon: item.icon,
    hint: ['G', item.hotkey.toUpperCase()],
    keywords: ['ir para', 'abrir'],
    run: () => router.push(item.path),
  })),
  {
    id: 'new:contact',
    group: 'Criar',
    label: 'Novo contato',
    icon: UserPlus,
    phase: 1,
    keywords: ['pessoa', 'lead'],
    run: soon('O cadastro de contatos', 1),
  },
  {
    id: 'new:company',
    group: 'Criar',
    label: 'Nova empresa',
    icon: Building2,
    phase: 1,
    keywords: ['novo', 'cnpj'],
    run: soon('O cadastro de empresas', 1),
  },
  {
    id: 'new:task',
    group: 'Criar',
    label: 'Nova tarefa',
    icon: ListChecks,
    phase: 1,
    keywords: ['novo', 'follow-up'],
    run: soon('O cadastro de tarefas', 1),
  },
  {
    id: 'new:opportunity',
    group: 'Criar',
    label: 'Nova oportunidade',
    icon: SquareKanban,
    phase: 2,
    keywords: ['novo', 'negócio', 'deal'],
    run: soon('O pipeline', 2),
  },
  {
    id: 'new:contract',
    group: 'Criar',
    label: 'Novo contrato',
    icon: FileSignature,
    phase: 2,
    run: soon('O módulo de contratos', 2),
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

const results = computed(() => filterCommands(commands.value, query.value))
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
              placeholder="Buscar páginas e ações…"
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
                <span class="flex-1 truncate font-normal">{{ cmd.label }}</span>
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
                A busca de contatos, empresas e contratos chega na Fase 1.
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
            <span class="ml-auto hidden sm:inline">Busca de registros: Fase 1</span>
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
