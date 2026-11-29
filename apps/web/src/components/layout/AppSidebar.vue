<script setup>
import { PanelLeftClose, PanelLeftOpen } from 'lucide-vue-next'
import { useRoute } from 'vue-router'

import BaseTooltip from '@/components/ui/BaseTooltip.vue'
import { NAV_ITEMS, SETTINGS_ITEM } from '@/lib/navigation'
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
  return item.path === '/' ? route.path === '/' : route.path.startsWith(item.path)
}
</script>

<template>
  <aside
    class="flex h-full shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-base ease-out"
    :class="collapsed ? 'w-sidebar-collapsed' : 'w-sidebar'"
    aria-label="Menu principal"
  >
    <!-- Marca -->
    <div class="flex h-14 items-center gap-2.5 px-4" :class="collapsed && 'justify-center px-0'">
      <div
        class="flex size-8 shrink-0 items-center justify-center rounded-lg bg-brand text-white"
        aria-hidden="true"
      >
        <svg viewBox="0 0 32 32" class="size-5">
          <circle cx="16" cy="9.5" r="2.4" fill="currentColor" />
          <rect x="13.8" y="13.5" width="4.4" height="10" rx="2.2" fill="currentColor" />
        </svg>
      </div>
      <div v-if="!collapsed" class="min-w-0 leading-tight">
        <p class="truncate text-[15px] font-normal tracking-tightish text-fg">Integradata</p>
        <p class="text-[11px] text-muted">CRM</p>
      </div>
    </div>

    <!-- Navegação -->
    <nav class="flex flex-1 flex-col gap-0.5 px-3 py-2" :class="collapsed && 'items-center px-2'">
      <BaseTooltip
        v-for="item in NAV_ITEMS"
        :key="item.name"
        :text="item.label"
        :disabled="!collapsed"
      >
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
    </nav>

    <!-- Rodapé -->
    <div
      class="flex flex-col gap-0.5 border-t border-border px-3 py-3"
      :class="collapsed && 'items-center px-2'"
    >
      <BaseTooltip :text="SETTINGS_ITEM.label" :disabled="!collapsed">
        <RouterLink
          :to="SETTINGS_ITEM.path"
          :aria-label="collapsed ? SETTINGS_ITEM.label : undefined"
          :aria-current="isActive(SETTINGS_ITEM) ? 'page' : undefined"
          class="flex h-9 items-center gap-3 rounded-md text-[13.5px] font-normal transition-colors duration-fast"
          :class="[
            collapsed ? 'w-10 justify-center' : 'w-full px-2.5',
            isActive(SETTINGS_ITEM)
              ? 'bg-brand-soft text-brand-fg'
              : 'text-muted hover:bg-surface-muted hover:text-fg',
          ]"
          @click="emit('navigate')"
        >
          <component
            :is="SETTINGS_ITEM.icon"
            class="size-[18px] shrink-0"
            :stroke-width="1.6"
            aria-hidden="true"
          />
          <span v-if="!collapsed">{{ SETTINGS_ITEM.label }}</span>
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
