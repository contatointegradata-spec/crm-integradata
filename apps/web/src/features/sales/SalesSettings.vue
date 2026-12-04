<script setup>
/**
 * Configuração da Kiwify e da Shopify (ADR-060). Cada plataforma manda os pedidos para uma URL
 * de webhook do CRM; o segredo colado aqui (token da Kiwify ou chave de assinatura da Shopify)
 * serve para conferir que o aviso veio mesmo dela. Fica criptografado no banco.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { reactive, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useToast } from '@/composables/useToast'
import { pipelinesApi, salesApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const PROVIDERS = {
  kiwify: {
    name: 'Kiwify',
    secretLabel: 'Token do webhook',
    secretHint: 'Kiwify › Apps › Webhooks › Criar webhook: copie o token gerado.',
    steps:
      'Na Kiwify, crie o webhook com a URL abaixo e marque os eventos: compra aprovada, ' +
      'reembolso, chargeback, carrinho abandonado e boleto/Pix gerado.',
  },
  shopify: {
    name: 'Shopify',
    secretLabel: 'Chave de assinatura dos webhooks',
    secretHint:
      'Shopify › Configurações › Notificações › Webhooks: a chave aparece no fim da página.',
    steps:
      'Na Shopify, crie um webhook (formato JSON) para cada evento: Criação de pedido, ' +
      'Pagamento de pedido, Cancelamento de pedido e Criação de reembolso.',
  },
}

const toast = useToast()
const qc = useQueryClient()
const auth = useAuthStore()
const channels = useQuery({ queryKey: ['sales', 'channels'], queryFn: salesApi.channels })
const pipelines = useQuery({ queryKey: ['pipelines'], queryFn: () => pipelinesApi.list() })

// Um formulário por plataforma, preenchido com o que já está salvo (o segredo nunca volta).
const forms = reactive({})
watch(
  () => channels.data.value,
  (list) => {
    for (const c of list ?? []) {
      forms[c.provider] = {
        is_active: c.configured ? c.is_active : true,
        secret: '',
        shop_domain: c.shop_domain ?? '',
        send_capi: c.send_capi,
        pipeline_id: c.pipeline_id ?? null,
      }
    }
  },
  { immediate: true },
)

const save = useMutation({
  mutationFn: (provider) => {
    const f = forms[provider]
    return salesApi.saveChannel(provider, {
      is_active: f.is_active,
      secret: f.secret.trim() || null,
      shop_domain: provider === 'shopify' ? f.shop_domain.trim() || null : null,
      send_capi: f.send_capi,
      pipeline_id: f.pipeline_id || null,
    })
  },
  onSuccess: (_, provider) => {
    forms[provider].secret = ''
    qc.invalidateQueries({ queryKey: ['sales'] })
    toast.success(`${PROVIDERS[provider].name} salva.`)
  },
  onError: (err) => toast.error(errorMessage(err)),
})

const pipelineOptions = () =>
  (pipelines.data.value ?? []).map((p) => ({ value: p.id, label: p.name }))
</script>

<template>
  <p v-if="channels.isPending.value" class="text-sm text-muted">Carregando…</p>
  <div v-else class="grid gap-3 lg:grid-cols-2">
    <form
      v-for="c in channels.data.value ?? []"
      :key="c.provider"
      class="card space-y-3 p-4"
      @submit.prevent="save.mutate(c.provider)"
    >
      <div class="flex flex-wrap items-center gap-2">
        <p class="text-[15px]">{{ PROVIDERS[c.provider].name }}</p>
        <StatusBadge :tone="c.configured && c.is_active ? 'success' : 'neutral'">
          {{ c.configured ? (c.is_active ? 'Recebendo' : 'Pausada') : 'Não configurada' }}
        </StatusBadge>
        <span v-if="c.last_event_at" class="text-xs text-subtle">
          último pedido {{ formatDateTime(c.last_event_at) }}
        </span>
      </div>
      <p class="text-sm text-muted">{{ PROVIDERS[c.provider].steps }}</p>
      <SecretBox label="URL do webhook" :value="c.webhook_url" />

      <template v-if="auth.user?.role === 'admin' && forms[c.provider]">
        <BaseInput
          v-model="forms[c.provider].secret"
          type="password"
          autocomplete="off"
          :label="PROVIDERS[c.provider].secretLabel"
          :placeholder="c.secret_hint ? `Salvo (termina em ${c.secret_hint})` : ''"
          :hint="PROVIDERS[c.provider].secretHint"
        />
        <BaseInput
          v-if="c.provider === 'shopify'"
          v-model="forms[c.provider].shop_domain"
          label="Domínio da loja"
          placeholder="sualoja.myshopify.com"
          hint="Só pedidos desta loja são aceitos."
        />
        <BaseSelect
          v-model="forms[c.provider].pipeline_id"
          label="Pipeline das vendas"
          placeholder="Pipeline padrão"
          :options="pipelineOptions()"
        />
        <div class="flex flex-col gap-2">
          <BaseCheckbox
            v-model="forms[c.provider].send_capi"
            label="Enviar a compra para a Meta (Conversions API, evento Purchase)"
          />
          <BaseCheckbox v-model="forms[c.provider].is_active" label="Receber pedidos" />
        </div>
        <BaseButton
          type="submit"
          size="sm"
          :loading="save.isPending.value && save.variables.value === c.provider"
        >
          Salvar
        </BaseButton>
      </template>
    </form>
  </div>
</template>
