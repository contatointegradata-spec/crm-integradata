import { useEventListener } from '@vueuse/core'
import { useRouter } from 'vue-router'

import { createSequenceMatcher, isTypingTarget } from '@/lib/hotkeys'
import { ALL_NAV_ITEMS } from '@/lib/navigation'
import { useUiStore } from '@/stores/ui'

/**
 * Atalhos globais do app (montado uma vez, no layout):
 *   Ctrl/⌘ K  paleta de comandos (funciona até dentro de campos)
 *   /         busca (abre a paleta)
 *   ?         folha de atalhos
 *   N         criar registro
 *   [         recolher/expandir menu lateral
 *   G + letra navegar (G C contatos, G E empresas, ...)
 */
export function useGlobalHotkeys() {
  const ui = useUiStore()
  const router = useRouter()

  const navByHotkey = Object.fromEntries(ALL_NAV_ITEMS.map((i) => [`g ${i.hotkey}`, i.path]))
  const actions = {
    ...Object.fromEntries(
      Object.entries(navByHotkey).map(([seq, path]) => [seq, () => router.push(path)]),
    ),
    '/': () => ui.openPalette(),
    '?': () => ui.openShortcuts(),
    n: () => ui.openPalette('Novo'),
    '[': () => ui.toggleSidebar(),
  }
  const feed = createSequenceMatcher(Object.keys(actions))

  useEventListener(window, 'keydown', (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault()
      if (ui.paletteOpen) ui.closePalette()
      else ui.openPalette()
      return
    }

    if (event.metaKey || event.ctrlKey || event.altKey || event.repeat) return
    if (ui.paletteOpen || ui.shortcutsOpen) return
    if (isTypingTarget(event.target)) return

    const matched = feed(event.key)
    if (matched) {
      event.preventDefault()
      actions[matched]()
    }
  })
}
