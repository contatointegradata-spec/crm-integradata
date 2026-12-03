<script setup>
import AppLogo from '@/components/ui/AppLogo.vue'
import { ChevronDown, PanelLeftClose, PanelLeftOpen } from 'lucide-vue-next'
import { reactive, watch } from 'vue'
import { useRoute } from 'vue-router'

import BaseTooltip from '@/components/ui/BaseTooltip.vue'
import { FOOTER_ITEMS, NAV_ITEMS } from '@/lib/navigation'
import { useUiStore } from '@/stores/ui'

defineProps({
  collapsed: { type: Boolean, default: false },
  /** No celular a sidebar vira gaveta e não mostra o botão de recolher. */
  mobile: { type: Boolean, default: false },
})
const emit = defineEmits(['navigate'])

const ui = useUiStore()
const route = useRoute()

function isActive(item) {
  if (item.path === '/' || item.exact) return route.path === item.path
  return route.path === item.path || route.path.startsWith(item.path + '/')
}

// Grupos com submenu (ex.: Marketing): aberto/fechado fica salvo no navegador.
const GROUPS_KEY = 'crm.navGroupsOpen'
function readGroups() {
  try {
    return JSON.parse(localStorage.getItem(GROUPS_KEY) || '{}')
  } catch {
    return {}
  }
}
const openGroups = reactive(readGroups())
function toggleGroup(item) {
  openGroups[item.name] = !openGroups[item.name]
  try {
    localStorage.setItem(GROUPS_KEY, JSON.stringify(openGroups))
  } catch {
    /* sem persistência, tudo bem */
  }
}
// Entrar numa página do grupo (link, atalho G+M, Ctrl+K) abre o submenu.
watch(
  () => route.path,
  () => {
    for (const item of NAV_ITEMS) {
      if (item.children && isActive(item)) openGroups[item.name] = true
    }
  },
  { immediate: true },
)
</script>

<template>
  <aside
    class="flex h-full shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-base ease-out"
    :class="collapsed ? 'w-sidebar-collapsed' : 'w-sidebar'"
    aria-label="Menu principal"
  >
    <!-- Marca -->
    <div class="flex h-14 items-center gap-2.5 px-4" :class="collapsed && 'justify-center px-0'">
      <AppLogo :size="32" aria-hidden="true" />
      <div v-if="!collapsed" class="min-w-0 leading-tight">
        <p class="truncate text-[15px] font-normal tracking-tightish text-fg">Integradata</p>
        <p class="text-[11px] text-muted">CRM</p>
      </div>
    </div>

    <!-- Navegação -->
    <nav class="flex flex-1 flex-col gap-0.5 px-3 py-2" :class="collapsed && 'items-center px-2'">
      <template v-for="item in NAV_ITEMS" :key="item.name">
        <!-- Grupo com submenu: expandido mostra os filhos; recolhido vira link para o 1º -->
        <div v-if="item.children && !collapsed" class="flex flex-col gap-0.5">
          <button
            type="button"
            class="flex h-9 w-full items-center gap-3 rounded-md px-2.5 text-[13.5px] font-normal transition-colors duration-fast"
            :class="
              isActive(item) && !openGroups[item.name]
                ? 'bg-brand-soft text-brand-fg'
                : 'text-muted hover:bg-surface-muted hover:text-fg'
            "
            :aria-expanded="!!openGroups[item.name]"
            :aria-controls="`nav-group-${item.name}`"
            @click="toggleGroup(item)"
          >
            <component
              :is="item.icon"
              class="size-[18px] shrink-0"
              :stroke-width="1.6"
              aria-hidden="true"
            />
            <span class="flex-1 truncate text-left">{{ item.label }}</span>
            <ChevronDown
              class="size-4 shrink-0 transition-transform duration-fast"
              :class="openGroups[item.name] ? 'rotate-180' : ''"
              aria-hidden="true"
            />
          </button>
          <ul
            v-show="openGroups[item.name]"
            :id="`nav-group-${item.name}`"
            class="ml-[21px] flex flex-col gap-0.5 border-l border-border pl-2"
          >
            <li v-for="child in item.children" :key="child.name">
              <RouterLink
                :to="child.path"
                :aria-current="isActive(child) ? 'page' : undefined"
                class="flex h-8 items-center gap-2.5 rounded-md px-2.5 text-[13px] font-normal transition-colors duration-fast"
                :class="
                  isActive(child)
                    ? 'bg-brand-soft text-brand-fg'
                    : 'text-muted hover:bg-surface-muted hover:text-fg'
                "
                @click="emit('navigate')"
              >
                <component
                  :is="child.icon"
                  class="size-4 shrink-0"
                  :stroke-width="1.6"
                  aria-hidden="true"
                />
                <span class="truncate">{{ child.label }}</span>
              </RouterLink>
            </li>
          </ul>
        </div>

        <BaseTooltip v-else :text="item.label" :disabled="!collapsed">
          <RouterLink
            :to="item.path"
            :aria-label="collapsed ? item.label : undefined"
            :aria-current="isActive(item) ? 'page' : undefined"
            class="group flex h-9 items-center gap-3 rounded-md text-[13.5px] font-normal transition-colors duration-fast"
            :class="[
              collapsed ? 'w-10 justify-center' : 'w-full px-2.5',
              isActive(item)
                ? 'bg-brand-soft text-brand-fg'
                : 'text-muted hover:bg-surface-muted hover:text-fg',
            ]"
            @click="emit('navigate')"
          >
            <component
              :is="item.icon"
              class="size-[18px] shrink-0"
              :stroke-width="1.6"
              aria-hidden="true"
            />
            <span v-if="!collapsed" class="truncate">{{ item.label }}</span>
          </RouterLink>
        </BaseTooltip>
      </template>
    </nav>

    <!-- Rodapé -->
    <div
      class="flex flex-col gap-0.5 border-t border-border px-3 py-3"
      :class="collapsed && 'items-center px-2'"
    >
      <BaseTooltip
        v-for="item in FOOTER_ITEMS"
        :key="item.name"
        :text="item.label"
        :disabled="!collapsed"
      >
        <RouterLink
          :to="item.path"
          :aria-label="collapsed ? item.label : undefined"
          :aria-current="isActive(item) ? 'page' : undefined"
          class="flex h-9 items-center gap-3 rounded-md text-[13.5px] font-normal transition-colors duration-fast"
          :class="[
            collapsed ? 'w-10 justify-center' : 'w-full px-2.5',
            isActive(item)
              ? 'bg-brand-soft text-brand-fg'
              : 'text-muted hover:bg-surface-muted hover:text-fg',
          ]"
          @click="emit('navigate')"
        >
          <component
            :is="item.icon"
            class="size-[18px] shrink-0"
            :stroke-width="1.6"
            aria-hidden="true"
          />
          <span v-if="!collapsed">{{ item.label }}</span>
        </RouterLink>
      </BaseTooltip>

      <BaseTooltip v-if="!mobile" text="Expandir menu  [" :disabled="!collapsed">
        <button
          type="button"
          class="flex h-9 items-center gap-3 rounded-md text-[13.5px] font-normal text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-fg"
          :class="collapsed ? 'w-10 justify-center' : 'w-full px-2.5'"
          :aria-label="collapsed ? 'Expandir menu lateral' : 'Recolher menu lateral'"
          :aria-expanded="!collapsed"
          @click="ui.toggleSidebar()"
        >
          <component
            :is="collapsed ? PanelLeftOpen : PanelLeftClose"
            class="size-[18px] shrink-0"
            :stroke-width="1.6"
            aria-hidden="true"
          />
          <span v-if="!collapsed">Recolher</span>
        </button>
      </BaseTooltip>
    </div>
  </aside>
</template>
