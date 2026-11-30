<script setup>
import { watch } from 'vue'
import { useRoute } from 'vue-router'

import AppSidebar from '@/components/layout/AppSidebar.vue'
import AppTopbar from '@/components/layout/AppTopbar.vue'
import CommandPalette from '@/components/layout/CommandPalette.vue'
import GlobalCreate from '@/components/layout/GlobalCreate.vue'
import ShortcutsDialog from '@/components/layout/ShortcutsDialog.vue'
import { useGlobalHotkeys } from '@/composables/useGlobalHotkeys'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const route = useRoute()

useGlobalHotkeys()

// Fecha a gaveta do celular ao trocar de página.
watch(
  () => route.fullPath,
  () => (ui.mobileNavOpen = false),
)
</script>

<template>
  <a
    href="#conteudo"
    class="sr-only z-[70] rounded-md bg-brand px-3 py-2 text-sm text-white focus:not-sr-only focus:fixed focus:left-3 focus:top-3"
  >
    Pular para o conteúdo
  </a>

  <div class="flex h-dvh overflow-hidden bg-bg">
    <!-- Desktop -->
    <AppSidebar class="hidden md:flex" :collapsed="ui.sidebarCollapsed" />

    <!-- Celular: gaveta -->
    <Transition name="fade">
      <div
        v-if="ui.mobileNavOpen"
        class="fixed inset-0 z-40 bg-fg/20 md:hidden"
        @click="ui.mobileNavOpen = false"
      />
    </Transition>
    <Transition name="slide-left">
      <AppSidebar
        v-if="ui.mobileNavOpen"
        mobile
        class="fixed inset-y-0 left-0 z-50 shadow-popover md:hidden"
        @navigate="ui.mobileNavOpen = false"
        @keydown.esc="ui.mobileNavOpen = false"
      />
    </Transition>

    <div class="flex min-w-0 flex-1 flex-col">
      <AppTopbar />
      <main id="conteudo" class="flex-1 overflow-y-auto" tabindex="-1">
        <RouterView v-slot="{ Component }">
          <Transition name="fade" mode="out-in">
            <component :is="Component" />
          </Transition>
        </RouterView>
      </main>
    </div>
  </div>

  <CommandPalette />
  <ShortcutsDialog />
  <GlobalCreate />
</template>
