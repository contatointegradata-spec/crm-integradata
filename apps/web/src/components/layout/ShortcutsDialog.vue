<script setup>
import BaseDialog from '@/components/ui/BaseDialog.vue'
import KbdKey from '@/components/ui/KbdKey.vue'
import { modKeyLabel } from '@/lib/hotkeys'
import { ALL_NAV_ITEMS } from '@/lib/navigation'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()

const general = [
  { keys: [modKeyLabel, 'K'], label: 'Paleta de comandos' },
  { keys: ['/'], label: 'Buscar' },
  { keys: ['N'], label: 'Criar novo registro' },
  { keys: ['['], label: 'Recolher/expandir menu lateral' },
  { keys: ['?'], label: 'Mostrar esta ajuda' },
  { keys: ['Esc'], label: 'Fechar janela ou cancelar edição' },
]

const navigation = ALL_NAV_ITEMS.map((i) => ({
  keys: ['G', i.hotkey.toUpperCase()],
  label: i.label,
}))
</script>

<template>
  <BaseDialog
    :open="ui.shortcutsOpen"
    title="Atalhos de teclado"
    width="max-w-2xl"
    @close="ui.shortcutsOpen = false"
  >
    <div class="grid gap-x-10 gap-y-6 sm:grid-cols-2">
      <section>
        <h3 class="mb-2 text-[11px] font-normal uppercase tracking-wider text-subtle">Geral</h3>
        <dl class="divide-y divide-border">
          <div v-for="s in general" :key="s.label" class="flex items-center justify-between py-2">
            <dt class="text-sm text-fg">{{ s.label }}</dt>
            <dd class="flex gap-1">
              <KbdKey v-for="k in s.keys" :key="k">{{ k }}</KbdKey>
            </dd>
          </div>
        </dl>
      </section>
      <section>
        <h3 class="mb-2 text-[11px] font-normal uppercase tracking-wider text-subtle">
          Navegar (G depois a tecla)
        </h3>
        <dl class="divide-y divide-border">
          <div
            v-for="s in navigation"
            :key="s.label"
            class="flex items-center justify-between py-2"
          >
            <dt class="text-sm text-fg">{{ s.label }}</dt>
            <dd class="flex gap-1">
              <KbdKey v-for="k in s.keys" :key="k">{{ k }}</KbdKey>
            </dd>
          </div>
        </dl>
      </section>
    </div>
  </BaseDialog>
</template>
