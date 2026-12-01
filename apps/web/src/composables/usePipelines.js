import { useQuery } from '@tanstack/vue-query'
import { computed, watchEffect } from 'vue'

import { pipelinesApi } from '@/lib/crm'
import { useUiStore } from '@/stores/ui'

/**
 * Pipelines (com etapas) e o pipeline selecionado no topo.
 * Se o salvo no navegador não existir mais (arquivado/excluído), cai no primeiro.
 */
export function usePipelines() {
  const ui = useUiStore()
  const query = useQuery({
    queryKey: ['pipelines'],
    queryFn: () => pipelinesApi.list(),
    staleTime: 5 * 60_000,
  })
  const pipelines = computed(() => query.data.value ?? [])
  const current = computed(
    () => pipelines.value.find((p) => p.id === ui.pipelineId) ?? pipelines.value[0] ?? null,
  )
  watchEffect(() => {
    if (current.value && current.value.id !== ui.pipelineId) ui.pipelineId = current.value.id
  })
  return { pipelines, current, query, select: (id) => (ui.pipelineId = id) }
}
