<script setup>
import { onClickOutside } from '@vueuse/core'
import { Keyboard, LogOut } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import { useToast } from '@/composables/useToast'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const auth = useAuthStore()
const ui = useUiStore()
const router = useRouter()
const toast = useToast()

const open = ref(false)
const root = ref(null)
onClickOutside(root, () => (open.value = false))

const initials = computed(() =>
  (auth.user?.name ?? '?')
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join(''),
)

async function logout() {
  open.value = false
  try {
    await auth.logout()
  } catch {
    toast.error('Não foi possível encerrar a sessão no servidor.')
  }
  router.push({ name: 'login' })
}

function shortcuts() {
  open.value = false
  ui.openShortcuts()
}
</script>

<template>
  <div ref="root" class="relative" @keydown.esc="open = false">
    <button
      type="button"
      class="flex size-8 items-center justify-center rounded-full bg-brand-soft text-xs font-normal text-brand-fg transition-shadow duration-fast hover:ring-4 hover:ring-brand/10"
      :aria-expanded="open"
      aria-haspopup="menu"
      :aria-label="`Conta de ${auth.user?.name ?? 'usuário'}`"
      @click="open = !open"
    >
      {{ initials }}
    </button>

    <Transition name="pop">
      <div
        v-if="open"
        role="menu"
        class="absolute right-0 top-full z-40 mt-2 w-60 rounded-lg border border-border bg-bg p-1.5 shadow-popover"
      >
        <div class="px-2.5 py-2">
          <p class="truncate text-sm font-normal text-fg">{{ auth.user?.name }}</p>
          <p class="truncate text-xs text-muted">{{ auth.user?.email }}</p>
        </div>
        <div class="my-1 h-px bg-border" />
        <button
          type="button"
          role="menuitem"
          class="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm text-fg hover:bg-surface-muted"
          @click="shortcuts"
        >
          <Keyboard class="size-4 text-muted" aria-hidden="true" /> Atalhos de teclado
        </button>
        <button
          type="button"
          role="menuitem"
          class="flex w-full items-center gap-2.5 rounded-md px-2.5 py-2 text-left text-sm text-fg hover:bg-surface-muted"
          @click="logout"
        >
          <LogOut class="size-4 text-muted" aria-hidden="true" /> Sair
        </button>
      </div>
    </Transition>
  </div>
</template>
