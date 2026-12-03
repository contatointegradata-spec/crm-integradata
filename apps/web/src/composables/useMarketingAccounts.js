import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, watchEffect } from 'vue'

import { marketingApi } from '@/lib/crm'
import { useUiStore } from '@/stores/ui'

/**
 * Contas de marketing (Integradata + clientes de tráfego) e a escolhida no topo.
 *
 * A escolhida vai no header de todas as chamadas /marketing (lib/api.js). Ao trocar, o cache
 * de marketing é descartado para as telas buscarem de novo os dados da outra conta.
 * A chave 'marketing-accounts' fica fora de 'marketing' de propósito: não some na troca.
 */
export function useMarketingAccounts() {
  const ui = useUiStore()
  const qc = useQueryClient()
  const query = useQuery({
    queryKey: ['marketing-accounts', 'switcher'],
    queryFn: () => marketingApi.accounts(),
    staleTime: 60_000,
  })
  const accounts = computed(() => query.data.value ?? [])
  const house = computed(() => accounts.value.find((a) => a.is_house) ?? null)
  const current = computed(
    () =>
      accounts.value.find((a) => a.id === ui.marketingAccountId) ??
      house.value ?? { id: null, name: 'Integradata', is_house: true },
  )
  // Conta salva que foi arquivada ou apagada: volta para a Integradata.
  watchEffect(() => {
    if (query.isSuccess.value && ui.marketingAccountId && current.value.is_house) {
      ui.marketingAccountId = null
    }
  })

  function select(id) {
    const next = id && id !== house.value?.id ? id : null
    if (next === ui.marketingAccountId) return
    ui.marketingAccountId = next
    qc.removeQueries({ queryKey: ['marketing'] })
  }

  const isHouse = computed(() => current.value.is_house)
  // "Conectar a Meta": a da Integradata fica em Configurações; a do cliente, em Clientes.
  const connectRoute = computed(() =>
    isHouse.value
      ? { name: 'settings', query: { secao: 'integracoes' } }
      : { name: 'marketing-clients', query: { conectar: current.value.id } },
  )

  return { accounts, house, current, query, select, isHouse, connectRoute }
}
