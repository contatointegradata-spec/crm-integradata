<script setup>
import { Check, ChevronDown, Keyboard, Megaphone, Menu, Plus, Search } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import UserMenu from '@/components/layout/UserMenu.vue'
import BaseButton from '@/components/ui/BaseButton.vue'
import BaseTooltip from '@/components/ui/BaseTooltip.vue'
import KbdKey from '@/components/ui/KbdKey.vue'
import PopoverPanel from '@/components/ui/PopoverPanel.vue'
import { useMarketingAccounts } from '@/composables/useMarketingAccounts'
import { usePipelines } from '@/composables/usePipelines'
import { modKeyLabel } from '@/lib/hotkeys'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
const router = useRouter()
const { pipelines, current, select } = usePipelines()
const pipelineOpen = ref(false)

// Nas telas de Marketing o seletor do topo troca a conta (Integradata ou cliente de tráfego).
const route = useRoute()
const inMarketing = computed(() => route.path.startsWith('/marketing'))
const marketing = useMarketingAccounts()
const accountOpen = ref(false)
function chooseAccount(id, close) {
  marketing.select(id)
  close()
}

function choosePipeline(id, close) {
  select(id)
  close()
  if (router.currentRoute.value.name !== 'pipeline') router.push('/pipeline')
}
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
      <!-- Seletor de conta de marketing (só nas telas de Marketing) -->
      <PopoverPanel v-if="inMarketing" v-model:open="accountOpen" align="right" width="w-64">
        <template #trigger="{ toggle }">
          <button
            type="button"
            data-popover-trigger
            class="flex h-9 max-w-[14rem] items-center gap-2 rounded-md border border-border px-3 text-[13px] font-normal transition-colors duration-fast hover:bg-surface-muted"
            :aria-expanded="accountOpen"
            aria-label="Escolher conta de marketing"
            @click="toggle"
          >
            <Megaphone class="size-3.5 shrink-0 text-muted" aria-hidden="true" />
            <span class="truncate">{{ marketing.current.value.name }}</span>
            <ChevronDown class="size-3.5 shrink-0 text-muted" aria-hidden="true" />
          </button>
        </template>
        <template #default="{ close }">
          <p class="px-2 pb-1 pt-1 text-[11px] uppercase tracking-wider text-subtle">
            Conta de marketing
          </p>
          <button
            v-for="a in marketing.accounts.value"
            :key="a.id"
            type="button"
            class="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[13px] hover:bg-surface-muted"
            @click="chooseAccount(a.id, close)"
          >
            <Check
              class="size-3.5 shrink-0"
              :class="a.id === marketing.current.value.id ? 'text-brand' : 'invisible'"
              aria-hidden="true"
            />
            <span class="truncate">{{ a.name }}</span>
            <span v-if="a.is_house" class="ml-auto text-[11px] text-subtle">sua empresa</span>
          </button>
          <RouterLink
            to="/marketing/clientes"
            class="mt-1 block border-t border-border px-2 pt-2 text-xs text-muted hover:text-brand"
            @click="close"
          >
            Gerenciar clientes de tráfego
          </RouterLink>
        </template>
      </PopoverPanel>

      <!-- Seletor de pipeline: troca o pipeline exibido no kanban/previsão -->
      <PopoverPanel
        v-if="pipelines.length && !inMarketing"
        v-model:open="pipelineOpen"
        align="right"
        width="w-60"
      >
        <template #trigger="{ toggle }">
          <button
            type="button"
            data-popover-trigger
            class="hidden h-9 items-center gap-2 rounded-md px-3 text-[13px] font-normal text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-fg lg:flex"
            :aria-expanded="pipelineOpen"
            aria-label="Selecionar pipeline"
            @click="toggle"
          >
            <span class="size-2 rounded-full bg-brand" aria-hidden="true" />
            {{ current?.name }}
            <ChevronDown class="size-3.5" aria-hidden="true" />
          </button>
        </template>
        <template #default="{ close }">
          <p class="px-2 pb-1 pt-1 text-[11px] uppercase tracking-wider text-subtle">Pipelines</p>
          <button
            v-for="p in pipelines"
            :key="p.id"
            type="button"
            class="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-[13px] hover:bg-surface-muted"
            @click="choosePipeline(p.id, close)"
          >
            <Check
              class="size-3.5"
              :class="p.id === current?.id ? 'text-brand' : 'invisible'"
              aria-hidden="true"
            />
            {{ p.name }}
          </button>
          <RouterLink
            to="/configuracoes?secao=pipelines"
            class="mt-1 block border-t border-border px-2 pt-2 text-xs text-muted hover:text-brand"
            @click="close"
          >
            Configurar pipelines
          </RouterLink>
        </template>
      </PopoverPanel>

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
