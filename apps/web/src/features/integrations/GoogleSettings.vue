<script setup>
/**
 * Conexão com o Google Agenda, no mesmo estilo da Meta: um botão no CRM.
 * O agente do WhatsApp usa a agenda conectada para oferecer horários e marcar reuniões com Meet.
 *
 * O Google exige um "cliente OAuth" (Client ID + Client Secret, criado uma vez no Google Cloud).
 * Ele pode ser colado aqui (fica criptografado no banco) ou vir do .env do servidor.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { googleApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const auth = useAuthStore()
const status = useQuery({ queryKey: ['google', 'status'], queryFn: googleApi.status })

// Volta do Google: ?google=ok|erro|cancelado
onMounted(() => {
  const result = route.query.google
  if (!result) return
  if (result === 'ok') toast.success('Google Agenda conectado.')
  else if (result === 'erro') toast.error('Não foi possível conectar o Google. Tente de novo.')
  router.replace({ query: { ...route.query, google: undefined } })
})

// Vai para a tela de consentimento do Google (sai do CRM e volta pelo callback).
const start = useMutation({
  mutationFn: googleApi.start,
  onSuccess: ({ url }) => window.location.assign(url),
  onError: (err) => toast.error(errorMessage(err)),
})

// Diálogo do cliente OAuth (só aparece se ainda não houver um, ou em "Trocar credenciais").
const dialogOpen = ref(false)
const form = reactive({ client_id: '', client_secret: '' })
const formError = ref('')
function openDialog() {
  form.client_id = status.data.value?.client_source === 'crm' ? status.data.value.client_id : ''
  form.client_secret = ''
  formError.value = ''
  dialogOpen.value = true
}
const saveAndConnect = useMutation({
  mutationFn: () =>
    googleApi.saveClient({
      client_id: form.client_id.trim(),
      client_secret: form.client_secret.trim(),
    }),
  onSuccess: () => {
    form.client_secret = ''
    qc.invalidateQueries({ queryKey: ['google'] })
    start.mutate() // salvou: já segue para o Google
  },
  onError: (err) => (formError.value = errorMessage(err)),
})

function connect() {
  if (status.data.value?.configured) start.mutate()
  else openDialog()
}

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
      <p v-if="!status.data.value.connected" class="text-sm text-muted">
        Conecte a conta Google da agenda onde as reuniões devem cair.
      </p>

      <div v-if="auth.user?.role === 'admin'" class="flex flex-wrap items-center gap-2">
        <BaseButton
          v-if="!status.data.value.connected || status.data.value.status !== 'connected'"
          :loading="start.isPending.value"
          @click="connect"
        >
          <svg viewBox="0 0 24 24" class="size-4" aria-hidden="true">
            <path
              fill="currentColor"
              d="M21.35 11.1H12v2.98h5.35c-.23 1.4-1.66 4.1-5.35 4.1-3.22 0-5.85-2.67-5.85-5.96S8.78 6.26 12 6.26c1.83 0 3.06.78 3.76 1.45l2.56-2.47C16.68 3.7 14.55 2.75 12 2.75 6.9 2.75 2.75 6.9 2.75 12S6.9 21.25 12 21.25c5.34 0 8.88-3.75 8.88-9.04 0-.6-.07-1.06-.15-1.51Z"
            />
          </svg>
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
        <button
          v-if="status.data.value.configured"
          type="button"
          class="text-[13px] text-muted underline-offset-2 hover:text-fg hover:underline"
          @click="openDialog"
        >
          Trocar credenciais OAuth
        </button>
      </div>
      <p v-else class="text-xs text-muted">Só um administrador pode conectar o Google.</p>
      <p v-if="status.data.value.client_source" class="text-xs text-subtle">
        Cliente OAuth:
        {{ status.data.value.client_source === 'crm' ? 'salvo no CRM' : 'do .env do servidor' }}
      </p>
    </template>

    <BaseDialog
      :open="dialogOpen"
      title="Credenciais do Google"
      width="max-w-xl"
      @close="dialogOpen = false"
    >
      <form class="space-y-4" @submit.prevent="saveAndConnect.mutate()">
        <ol class="list-decimal space-y-1 pl-5 text-sm text-muted">
          <li>
            No Google Cloud, ative a <strong>Google Calendar API</strong> e crie um
            <strong>ID do cliente OAuth</strong> do tipo "Aplicativo da Web".
          </li>
          <li>
            Em <strong>URIs de redirecionamento autorizados</strong> (não em "Origens JavaScript"),
            cole a URI abaixo.
          </li>
          <li>Copie o Client ID e o Client Secret para cá.</li>
        </ol>
        <SecretBox
          v-if="status.data.value"
          :value="status.data.value.redirect_uri"
          label="URI de redirecionamento"
        />
        <BaseInput
          v-model="form.client_id"
          label="Client ID"
          placeholder="123456-abc.apps.googleusercontent.com"
          autocomplete="off"
          required
        />
        <BaseInput
          v-model="form.client_secret"
          type="password"
          label="Client Secret"
          placeholder="GOCSPX-…"
          autocomplete="off"
          hint="Fica criptografado no banco do CRM."
          required
        />
        <p v-if="formError" role="alert" class="text-sm text-danger">{{ formError }}</p>
        <div class="flex justify-end gap-2 border-t border-border pt-4">
          <BaseButton variant="secondary" @click="dialogOpen = false">Cancelar</BaseButton>
          <BaseButton
            type="submit"
            :loading="saveAndConnect.isPending.value || start.isPending.value"
          >
            Salvar e conectar
          </BaseButton>
        </div>
      </form>
    </BaseDialog>
  </div>
</template>
