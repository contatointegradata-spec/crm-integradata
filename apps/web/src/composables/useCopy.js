import { useToast } from '@/composables/useToast'

/** Copia um texto para a área de transferência e avisa com um toast. */
export function useCopy() {
  const toast = useToast()
  return async function copy(text, label = 'Copiado') {
    try {
      await navigator.clipboard.writeText(text)
      toast.success(`${label}!`)
    } catch {
      toast.error('Não foi possível copiar. Selecione o texto e copie manualmente.')
    }
  }
}
