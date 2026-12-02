<script setup>
/**
 * Conexão com o Google Agenda (OAuth). O agente do WhatsApp usa a agenda conectada para
 * oferecer horários livres e marcar reuniões com link do Meet.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { googleApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'

const route = useRoute()
const router = useRouter()
const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const status = useQuery({ queryKey: ['google', 'status'], queryFn: googleApi.status })

// Volta do Google: ?google=ok|erro|cancelado
onMounted(() => {
  const result = route.query.google
  if (!result) return
  if (result === 'ok') toast.success('Google Agenda conectado.')
  else if (result === 'erro') toast.error('Não foi possível conectar o Google. Tente de novo.')
  router.replace({ query: { ...route.query, google: undefined } })
})

const connect = useMutation({
  mutationFn: googleApi.start,
  onSuccess: ({ url }) => window.location.assign(url),
  onError: (err) => toast.error(errorMessage(err)),
})
const disconnect = useMutation({
  mutationFn: googleApi.disconnect,
  onSuccess: () => qc.invalidateQueries({ queryKey: ['google'] }),
  onError: (err) => toast.error(errorMessage(err)),
})

async function askDisconnect() {
  const ok = await confirm({
    title: 'Desconectar o Google Agenda?',
    message: 'O agente do WhatsApp deixa de oferecer horários e marcar reuniões.',
    confirmLabel: 'Desconectar',
    danger: true,
  })
  if (ok) disconnect.mutate()
}
</script>

<template>
  <div class="card space-y-3 p-4">
    <p v-if="status.isPending.value" class="text-sm text-muted">Carregando…</p>
    <template v-else-if="status.data.value">
      <div class="flex flex-wrap items-center gap-2">
        <StatusBadge
          :tone="
            status.data.value.connected
              ? status.data.value.status === 'connected'
                ? 'success'
                : 'danger'
              : 'neutral'
          "
        >
          {{
            status.data.value.connected
              ? status.data.value.status === 'connected'
                ? 'Conectado'
                : 'Com erro'
              : 'Não conectado'
          }}
        </StatusBadge>
        <span v-if="status.data.value.email" class="text-sm">{{ status.data.value.email }}</span>
        <span v-if="status.data.value.connected_at" class="text-xs text-subtle">
          desde {{ formatDateTime(status.data.value.connected_at) }}
        </span>
      </div>
      <p v-if="status.data.value.last_error" class="text-sm text-danger">
        {{ status.data.value.last_error }}
      </p>

      <template v-if="!status.data.value.configured">
        <p class="text-sm text-muted">
          Para conectar, crie um cliente OAuth (tipo "Aplicativo da Web") no Google Cloud, ative a
          Google Calendar API, cadastre a URI de redirecionamento abaixo e defina
          <code>GOOGLE_OAUTH_CLIENT_ID</code> e <code>GOOGLE_OAUTH_CLIENT_SECRET</code> no servidor.
          Passo a passo em <code>docs/whatsapp-leads.md</code>.
        </p>
        <SecretBox :value="status.data.value.redirect_uri" label="URI de redirecionamento" />
      </template>
      <div v-else class="flex flex-wrap gap-2">
        <BaseButton
          v-if="!status.data.value.connected || status.data.value.status !== 'connected'"
          :loading="connect.isPending.value"
          @click="connect.mutate()"
        >
          {{ status.data.value.connected ? 'Reconectar' : 'Conectar conta Google' }}
        </BaseButton>
        <BaseButton
          v-if="status.data.value.connected"
          variant="secondary"
          :loading="disconnect.isPending.value"
          @click="askDisconnect"
        >
          Desconectar
        </BaseButton>
      </div>
    </template>
  </div>
</template>
