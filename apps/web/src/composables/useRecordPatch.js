import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { ref } from 'vue'

import { useToast } from '@/composables/useToast'
import { errorMessage, fieldErrors } from '@/lib/format'

/**
 * Salva alterações parciais (PATCH) de um contato/empresa, atualizando o cache na hora.
 *   const { patch, errors } = useRecordPatch(contactsApi, 'contacts', () => id)
 *   patch({ city: 'Patos de Minas' })
 * `errors` guarda o erro por campo da última tentativa (para mostrar embaixo do campo).
 */
export function useRecordPatch(resourceApi, prefix, getId) {
  const qc = useQueryClient()
  const toast = useToast()
  const errors = ref({})

  const mutation = useMutation({
    mutationFn: (body) => resourceApi.update(getId(), body),
    onSuccess: (record) => {
      errors.value = {}
      qc.setQueryData([prefix, getId()], record)
      // listas e timeline (status alterado vira evento) recarregam em segundo plano
      qc.invalidateQueries({ queryKey: [prefix, 'list'] })
      qc.invalidateQueries({ queryKey: [prefix, getId(), 'timeline'] })
    },
    onError: (err) => {
      errors.value = fieldErrors(err)
      toast.error(errorMessage(err))
    },
  })

  return { patch: (body) => mutation.mutateAsync(body).catch(() => null), errors, mutation }
}
