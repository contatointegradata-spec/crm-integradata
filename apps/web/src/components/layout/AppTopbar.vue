<script setup>
import { ChevronDown, Keyboard, Menu, Plus, Search } from 'lucide-vue-next'

import UserMenu from '@/components/layout/UserMenu.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseTooltip from '@/components/ui/BaseTooltip.vue'
import KbdKey from '@/components/ui/KbdKey.vue'
import { modKeyLabel } from '@/lib/hotkeys'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
</script>

<template>
  <header
    class="sticky top-0 z-30 flex h-14 shrink-0 items-center gap-3 border-b border-border bg-bg/90 px-4 backdrop-blur sm:px-6"
  >
    <button
      type="button"
      class="-ml-1 rounded-md p-2 text-muted hover:bg-surface-muted hover:text-fg md:hidden"
      aria-label="Abrir menu"
      @click="ui.mobileNavOpen = true"
    >
      <Menu class="size-5" aria-hidden="true" />
    </button>

    <!-- Busca global: abre a paleta de comandos -->
    <button
      type="button"
      class="group flex h-9 min-w-0 max-w-md flex-1 items-center gap-2.5 rounded-md border border-border bg-surface px-3 text-left text-sm text-muted transition-colors duration-fast hover:border-border-strong hover:bg-bg"
      aria-label="Buscar ou executar comando"
      aria-keyshortcuts="Control+K Meta+K"
      @click="ui.openPalette()"
    >
      <Search class="size-4 shrink-0" aria-hidden="true" />
      <span class="flex-1 truncate">Buscar ou executar comando…</span>
      <span class="hidden items-center gap-1 sm:flex" aria-hidden="true">
        <KbdKey>{{ modKeyLabel }}</KbdKey><KbdKey>K</KbdKey>
      </span>
    </button>

    <div class="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2">
      <!-- Seletor de pipeline: funcional na Fase 2 -->
      <BaseTooltip text="Pipelines chegam na Fase 2" placement="bottom">
        <button
          type="button"
          disabled
          class="hidden h-9 items-center gap-2 rounded-md px-3 text-[13px] font-normal text-muted opacity-70 lg:flex"
          aria-label="Selecionar pipeline (em breve)"
        >
          <span class="size-2 rounded-full bg-brand/60" aria-hidden="true" />
          Prospecção (outbound)
          <ChevronDown class="size-3.5" aria-hidden="true" />
        </button>
      </BaseTooltip>

      <BaseButton size="sm" class="hidden sm:inline-flex" @click="ui.openPalette('Novo')">
        <Plus class="size-4" aria-hidden="true" /> Novo
      </BaseButton>

      <BaseTooltip text="Atalhos  ?" placement="bottom">
        <BaseButton
          variant="ghost"
          size="icon"
          aria-label="Atalhos de teclado"
          @click="ui.openShortcuts()"
        >
          <Keyboard class="size-[18px]" :stroke-width="1.6" aria-hidden="true" />
        </BaseButton>
      </BaseTooltip>

      <UserMenu />
    </div>
  </header>
</template>
