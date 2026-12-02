<script setup>
/**
 * Conexão com a Meta por System User do Business Manager (ver docs/meta.md):
 * 1) colar o token e o App Secret → 2) escolher conta de anúncios e Página → 3) configurar o
 * webhook do Lead Ads no app da Meta com a URL e o token de verificação abaixo.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { CheckCircle2, CircleAlert, RefreshCw } from 'lucide-vue-next'
import { computed, reactive, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { marketingApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')

const conn = useQuery({ queryKey: ['marketing', 'connection'], queryFn: marketingApi.connection })
const c = computed(() => conn.data.value)
const refresh = () => qc.invalidateQueries({ queryKey: ['marketing'] })

// Passo 1: token
const form = reactive({ access_token: '', app_secret: '' })
const editingToken = ref(false)
const found = ref(null) // { ad_accounts, pages } logo após conectar
const connect = useMutation({
  mutationFn: () =>
    marketingApi.connect({
      access_token: form.access_token.trim(),
      app_secret: form.app_secret.trim() || null,
    }),
  onSuccess: (data) => {
    found.value = data
    form.access_token = form.app_secret = ''
    editingToken.value = false
    refresh()
    toast.success('Meta conectada. Agora escolha a conta de anúncios e a Página.')
  },
  onError: (err) => toast.error(errorMessage(err)),
})

// Passo 2: ativos
const options = useQuery({
  queryKey: ['marketing', 'options'],
  queryFn: marketingApi.options,
  enabled: () => !!c.value?.connected && isAdmin.value && !found.value,
})
const choices = computed(() => found.value ?? options.data.value)
const assets = reactive({ ad_account_id: null, page_id: null })
const accountOptions = computed(() =>
  (choices.value?.ad_accounts ?? []).map((a) => ({
    value: a.id,
    label: `${a.name} (${a.currency ?? '—'})`,
  })),
)
const pageOptions = computed(() =>
  (choices.value?.pages ?? []).map((p) => ({
    value: p.id,
    label: p.instagram ? `${p.name} + @${p.instagram.username}` : `${p.name} (sem Instagram)`,
  })),
)
const saveAssets = useMutation({
  mutationFn: () =>
    marketingApi.selectAssets({
      ad_account_id: assets.ad_account_id || c.value?.ad_account_id || null,
      page_id: assets.page_id || c.value?.page_id || null,
    }),
  onSuccess: () => {
    found.value = null
    refresh()
    toast.success('Conta e Página salvas')
  },
  onError: (err) => toast.error(errorMessage(err)),
})

const sync = useMutation({
  mutationFn: () => marketingApi.sync(30),
  onSuccess: (r) => {
    refresh()
    toast.success(`Sincronizado: ${r.campaigns} campanha(s), ${r.insight_days} dia(s) de métricas`)
  },
  onError: (err) => {
    refresh()
    toast.error(errorMessage(err))
  },
})

async function askDisconnect() {
  const ok = await confirm({
    title: 'Desconectar a Meta?',
    message: 'O token é apagado do CRM. As campanhas e métricas já copiadas continuam visíveis.',
    confirmLabel: 'Desconectar',
    danger: true,
  })
  if (!ok) return
  try {
    await marketingApi.disconnect()
    found.value = null
    refresh()
  } catch (err) {
    toast.error(errorMessage(err))
  }
}

const missing = computed(() => (c.value?.permissions ?? []).filter((p) => !p.granted))
</script>

<template>
  <div class="space-y-6">
    <p v-if="conn.isPending.value" class="text-sm text-muted">Carregando…</p>

    <!-- Não conectado (ou trocando o token) -->
    <form
      v-else-if="isAdmin && (!c?.connected || editingToken)"
      class="space-y-4 rounded-lg border border-border p-4"
      @submit.prevent="connect.mutate()"
    >
      <p class="text-sm text-muted">
        Use um <strong class="font-medium text-fg">System User</strong> do Business Manager
        (Configurações do negócio › Usuários do sistema) com acesso à conta de anúncios, à Página e
        ao Instagram. O passo a passo está em <code>docs/meta.md</code>.
      </p>
      <BaseInput
        v-model="form.access_token"
        label="Token de acesso do System User"
        type="password"
        autocomplete="off"
        required
      />
      <BaseInput
        v-model="form.app_secret"
        label="Chave secreta do app (App Secret)"
        type="password"
        autocomplete="off"
        hint="Necessária para o webhook do Lead Ads e para assinar as chamadas (appsecret_proof)."
      />
      <p class="text-xs text-muted">
        Os dois ficam criptografados no banco e nunca voltam para a tela.
      </p>
      <div class="flex gap-2">
        <BaseButton type="submit" :loading="connect.isPending.value">Conectar</BaseButton>
        <BaseButton v-if="editingToken" type="button" variant="ghost" @click="editingToken = false">
          Cancelar
        </BaseButton>
      </div>
    </form>

    <p v-else-if="!c?.connected" class="text-sm text-muted">
      A Meta ainda não foi conectada. Peça a um administrador.
    </p>

    <!-- Conectado -->
    <template v-if="c?.connected && !editingToken">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p class="flex items-center gap-2 text-[15px]">
            {{ c.meta_user_name }}
            <StatusBadge :tone="c.status === 'connected' ? 'success' : 'danger'">
              {{ c.status === 'connected' ? 'Conectada' : 'Com erro' }}
            </StatusBadge>
          </p>
          <p class="mt-0.5 text-xs text-muted">
            Graph API {{ c.graph_version }}
            <template v-if="c.last_sync_at">
              · sincronizado em {{ formatDateTime(c.last_sync_at) }}</template
            >
          </p>
        </div>
        <div class="flex gap-2">
          <BaseButton
            size="sm"
            variant="secondary"
            :disabled="!c.ad_account_id"
            :loading="sync.isPending.value"
            @click="sync.mutate()"
          >
            <RefreshCw class="size-4" aria-hidden="true" />
            Sincronizar agora
          </BaseButton>
          <template v-if="isAdmin">
            <BaseButton size="sm" variant="ghost" @click="editingToken = true">
              Trocar token
            </BaseButton>
            <BaseButton size="sm" variant="ghost" @click="askDisconnect">Desconectar</BaseButton>
          </template>
        </div>
      </div>

      <p
        v-if="c.last_error"
        class="flex gap-2 rounded-md bg-danger-soft px-3 py-2 text-sm text-danger-fg"
        role="alert"
      >
        <CircleAlert class="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        {{ c.last_error }}
      </p>

      <!-- Ativos -->
      <section class="space-y-3 rounded-lg border border-border p-4">
        <h3 class="text-sm font-medium">Conta de anúncios e Página</h3>
        <dl class="grid gap-2 text-sm sm:grid-cols-3">
          <div>
            <dt class="text-xs text-muted">Conta de anúncios</dt>
            <dd>{{ c.ad_account_name ?? '—' }}</dd>
          </div>
          <div>
            <dt class="text-xs text-muted">Página do Facebook</dt>
            <dd>{{ c.page_name ?? '—' }}</dd>
          </div>
          <div>
            <dt class="text-xs text-muted">Instagram</dt>
            <dd>{{ c.ig_username ? `@${c.ig_username}` : '—' }}</dd>
          </div>
        </dl>
        <form
          v-if="isAdmin && choices"
          class="grid items-end gap-3 sm:grid-cols-[1fr_1fr_auto]"
          @submit.prevent="saveAssets.mutate()"
        >
          <BaseSelect
            v-model="assets.ad_account_id"
            label="Trocar conta de anúncios"
            :options="accountOptions"
            placeholder="Manter"
          />
          <BaseSelect
            v-model="assets.page_id"
            label="Trocar Página"
            :options="pageOptions"
            placeholder="Manter"
          />
          <BaseButton type="submit" :loading="saveAssets.isPending.value">Salvar</BaseButton>
        </form>
      </section>

      <!-- Lead Ads -->
      <section v-if="isAdmin" class="space-y-3 rounded-lg border border-border p-4">
        <h3 class="flex items-center gap-2 text-sm font-medium">
          Lead Ads → CRM
          <StatusBadge :tone="c.leadgen_subscribed ? 'success' : 'warning'">
            {{ c.leadgen_subscribed ? 'Página inscrita' : 'Página não inscrita' }}
          </StatusBadge>
        </h3>
        <p class="text-sm text-muted">
          No app da Meta (Webhooks › Page), cadastre a URL e o token abaixo e assine o campo
          <code>leadgen</code>. Cada lead vira contato, oportunidade e tarefa pela fonte de captura
          “Meta Lead Ads”.
        </p>
        <SecretBox label="URL de retorno (callback)" :value="c.webhook_url" />
        <SecretBox label="Token de verificação" :value="c.verify_token" />
      </section>

      <!-- Permissões -->
      <section class="space-y-2 rounded-lg border border-border p-4">
        <h3 class="text-sm font-medium">Permissões do token</h3>
        <ul class="grid gap-1.5 text-sm sm:grid-cols-2">
          <li v-for="p in c.permissions" :key="p.name" class="flex items-start gap-2">
            <component
              :is="p.granted ? CheckCircle2 : CircleAlert"
              class="mt-0.5 size-4 shrink-0"
              :class="p.granted ? 'text-success-fg' : 'text-warning-fg'"
              aria-hidden="true"
            />
            <span>
              {{ p.label }} <code class="text-xs text-muted">{{ p.name }}</code>
              <span class="sr-only">{{ p.granted ? '(concedida)' : '(faltando)' }}</span>
            </span>
          </li>
        </ul>
        <p v-if="missing.length" class="text-xs text-muted">
          Para liberar o que falta, gere um novo token do System User marcando essas permissões.
        </p>
      </section>
    </template>
  </div>
</template>
