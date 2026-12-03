<script setup>
/**
 * Na página da empresa: transforma o cliente em "cliente de tráfego" (conta de marketing
 * própria) ou abre o marketing dele. Opcional: só vira conta quem você escolher.
 */
import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { Megaphone } from 'lucide-vue-next'
import { computed } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import { useMarketingAccounts } from '@/composables/useMarketingAccounts'
import { useToast } from '@/composables/useToast'
import { marketingApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const props = defineProps({ companyId: { type: String, required: true } })

const router = useRouter()
const toast = useToast()
const qc = useQueryClient()
const auth = useAuthStore()
const marketing = useMarketingAccounts()
const account = computed(() =>
  marketing.accounts.value.find((a) => a.company_id === props.companyId),
)

function openMarketing() {
  marketing.select(account.value.id)
  router.push({ name: 'marketing-dashboard' })
}

const create = useMutation({
  mutationFn: () => marketingApi.createAccount({ company_id: props.companyId }),
  onSuccess: (created) => {
    qc.invalidateQueries({ queryKey: ['marketing-accounts'] })
    toast.success('Agora é cliente de tráfego. Conecte a Meta dele.')
    router.push({ name: 'marketing-clients', query: { conectar: created.id } })
  },
  onError: (err) => toast.error(errorMessage(err)),
})
</script>

<template>
  <div
    class="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border p-3"
  >
    <p class="flex items-center gap-2 text-sm">
      <Megaphone class="size-4 text-muted" aria-hidden="true" />
      <span v-if="account">Cliente de tráfego</span>
      <span v-else class="text-muted">Gestão de tráfego (Meta)</span>
    </p>
    <BaseButton v-if="account" size="sm" variant="secondary" @click="openMarketing">
      Abrir marketing
    </BaseButton>
    <BaseButton
      v-else-if="auth.user?.role === 'admin'"
      size="sm"
      variant="secondary"
      :loading="create.isPending.value"
      @click="create.mutate()"
    >
      Gerenciar marketing
    </BaseButton>
  </div>
</template>
