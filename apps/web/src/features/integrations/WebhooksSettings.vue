<script setup>
/**
 * Webhooks de saída: o CRM avisa o n8n quando um lead chega, um contato é criado ou uma
 * oportunidade muda de etapa. Cada envio leva `X-CRM-Signature: sha256=<hmac>` (segredo abaixo)
 * e é repetido automaticamente com espera crescente se o destino falhar.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { ChevronDown, ChevronRight, Send, Trash2 } from 'lucide-vue-next'
import { reactive, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { webhooksApi } from '@/lib/crm'
import { errorMessage, formatDateTime, timeAgo } from '@/lib/format'

const EVENTS = {
  'lead.captured': 'Lead capturado',
  'contact.created': 'Contato criado',
  'opportunity.created': 'Oportunidade criada',
  'opportunity.stage_changed': 'Oportunidade mudou de etapa',
  'lead.qualified': 'Lead qualificado no WhatsApp',
  // O CRM pede ao n8n (fluxo 07) que escreva e envie um follow-up.
  'followup.due': 'Follow-up a enviar (fluxo 07 do n8n)',
  'marketing.client_lead': 'Lead de cliente de tráfego (Lead Ads)',
  'sale.paid': 'Venda aprovada (Kiwify/Shopify)',
  'sale.refunded': 'Venda reembolsada',
  'sale.abandoned': 'Carrinho abandonado (Kiwify)',
}
const DELIVERY = {
  success: { label: 'Entregue', tone: 'success' },
  pending: { label: 'Tentando', tone: 'warning' },
  failed: { label: 'Falhou', tone: 'danger' },
}

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const { data: hooks, isPending } = useQuery({ queryKey: ['webhooks'], queryFn: webhooksApi.list })
const invalidate = () => qc.invalidateQueries({ queryKey: ['webhooks'] })

const form = reactive({ name: 'n8n', url: '', events: Object.keys(EVENTS) })
const showForm = ref(false)
const create = useMutation({
  mutationFn: () => webhooksApi.create({ ...form }),
  onSuccess: () => {
    showForm.value = false
    form.url = ''
    invalidate()
    toast.success('Webhook cadastrado')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
const update = useMutation({
  mutationFn: ({ id, ...body }) => webhooksApi.update(id, body),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})
const remove = useMutation({
  mutationFn: (id) => webhooksApi.remove(id),
  onSuccess: invalidate,
})
async function askRemove(hook) {
  const ok = await confirm({
    title: `Excluir o webhook “${hook.name}”?`,
    message: 'O histórico de entregas dele também é apagado.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(hook.id)
}
async function askRotate(hook) {
  const ok = await confirm({
    title: 'Gerar novo segredo?',
    message: 'O n8n precisa ser atualizado com o novo segredo para validar as assinaturas.',
    confirmLabel: 'Gerar',
  })
  if (ok) update.mutate({ id: hook.id, rotate_secret: true })
}
function toggleEvent(hook, event) {
  const events = hook.events.includes(event)
    ? hook.events.filter((e) => e !== event)
    : [...hook.events, event]
  if (events.length) update.mutate({ id: hook.id, events })
}

// Entregas (abre por webhook)
const openId = ref(null)
const deliveries = useQuery({
  queryKey: ['webhooks', 'deliveries', openId],
  queryFn: () => webhooksApi.deliveries(openId.value),
  enabled: () => !!openId.value,
})
const test = useMutation({
  mutationFn: (id) => webhooksApi.test(id),
  onSuccess: (d) => {
    invalidate()
    if (d.status === 'success') toast.success(`Teste entregue (HTTP ${d.response_status})`)
    else toast.error(`Teste não entregue: ${d.last_error ?? 'erro desconhecido'}`)
  },
  onError: (err) => toast.error(errorMessage(err)),
})
const retry = useMutation({
  mutationFn: (id) => webhooksApi.retry(id),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})
</script>

<template>
  <div>
    <p class="mb-4 text-sm text-muted">
      O CRM envia os eventos abaixo para a URL cadastrada (em geral um nó <em>Webhook</em> do n8n).
      Cada envio é assinado com HMAC-SHA256 no header <code>X-CRM-Signature</code> e repetido
      automaticamente se o destino falhar.
    </p>

    <BaseButton v-if="!showForm" class="mb-5" @click="showForm = true">Novo webhook</BaseButton>
    <form
      v-else
      class="mb-5 space-y-4 rounded-lg border border-border p-4"
      @submit.prevent="create.mutate()"
    >
      <div class="grid gap-4 sm:grid-cols-[1fr_2fr]">
        <BaseInput v-model="form.name" label="Nome" maxlength="100" required />
        <BaseInput
          v-model="form.url"
          label="URL de destino"
          type="url"
          placeholder="https://n8n.seudominio.com/webhook/crm-eventos"
          required
        />
      </div>
      <fieldset>
        <legend class="mb-2 text-[13px] text-muted">Eventos</legend>
        <div class="grid gap-2 sm:grid-cols-2">
          <label
            v-for="(label, event) in EVENTS"
            :key="event"
            class="inline-flex items-center gap-2 text-sm"
          >
            <input v-model="form.events" type="checkbox" :value="event" class="accent-brand" />
            {{ label }}
          </label>
        </div>
      </fieldset>
      <div class="flex gap-2">
        <BaseButton type="submit" :loading="create.isPending.value">Cadastrar</BaseButton>
        <BaseButton type="button" variant="ghost" @click="showForm = false">Cancelar</BaseButton>
      </div>
    </form>

    <p v-if="isPending" class="text-sm text-muted">Carregando…</p>
    <p
      v-else-if="!hooks?.length"
      class="rounded-lg border border-border px-4 py-8 text-center text-sm text-muted"
    >
      Nenhum webhook cadastrado.
    </p>
    <ul v-else class="space-y-3">
      <li v-for="h in hooks" :key="h.id" class="rounded-lg border border-border p-4">
        <div class="flex flex-wrap items-start justify-between gap-3">
          <div class="min-w-0">
            <p class="flex items-center gap-2 text-sm">
              {{ h.name }}
              <StatusBadge :tone="h.is_active ? 'success' : 'neutral'">
                {{ h.is_active ? 'Ativo' : 'Pausado' }}
              </StatusBadge>
              <StatusBadge v-if="h.last_status" :tone="DELIVERY[h.last_status]?.tone">
                último envio: {{ DELIVERY[h.last_status]?.label }}
              </StatusBadge>
            </p>
            <p class="mt-0.5 break-all text-xs text-muted">{{ h.url }}</p>
          </div>
          <div class="flex flex-wrap gap-1">
            <BaseButton
              variant="secondary"
              size="sm"
              :loading="test.isPending.value && test.variables.value === h.id"
              @click="test.mutate(h.id)"
            >
              <Send class="size-3.5" aria-hidden="true" />
              Enviar teste
            </BaseButton>
            <BaseButton
              variant="ghost"
              size="sm"
              @click="update.mutate({ id: h.id, is_active: !h.is_active })"
            >
              {{ h.is_active ? 'Pausar' : 'Ativar' }}
            </BaseButton>
            <button
              type="button"
              class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-danger"
              :aria-label="`Excluir webhook ${h.name}`"
              @click="askRemove(h)"
            >
              <Trash2 class="size-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        <div class="mt-3 grid gap-2 sm:grid-cols-2">
          <BaseCheckbox
            v-for="(label, event) in EVENTS"
            :key="event"
            :model-value="h.events.includes(event)"
            :label="label"
            @update:model-value="toggleEvent(h, event)"
          />
        </div>

        <div class="mt-3">
          <SecretBox
            label="Segredo HMAC"
            :value="h.secret"
            hint="No n8n, use este segredo para conferir o header X-CRM-Signature."
          />
          <button type="button" class="mt-1 text-xs text-muted underline" @click="askRotate(h)">
            Gerar novo segredo
          </button>
        </div>

        <button
          type="button"
          class="mt-3 flex items-center gap-1 text-[13px] text-muted hover:text-fg"
          :aria-expanded="openId === h.id"
          @click="openId = openId === h.id ? null : h.id"
        >
          <component
            :is="openId === h.id ? ChevronDown : ChevronRight"
            class="size-4"
            aria-hidden="true"
          />
          Últimas entregas
        </button>
        <div v-if="openId === h.id" class="mt-2">
          <p v-if="deliveries.isPending.value" class="text-xs text-muted">Carregando…</p>
          <p v-else-if="!deliveries.data.value?.length" class="text-xs text-muted">
            Nenhuma entrega ainda.
          </p>
          <ul v-else class="divide-y divide-border rounded-md border border-border">
            <li
              v-for="d in deliveries.data.value"
              :key="d.id"
              class="flex flex-wrap items-center gap-2 px-3 py-2 text-xs"
            >
              <StatusBadge :tone="DELIVERY[d.status]?.tone">
                {{ DELIVERY[d.status]?.label }}
              </StatusBadge>
              <code>{{ d.event }}</code>
              <span class="text-muted" :title="formatDateTime(d.created_at)">
                {{ timeAgo(d.created_at) }} · {{ d.attempts }} tentativa(s)
                <template v-if="d.response_status"> · HTTP {{ d.response_status }}</template>
              </span>
              <span v-if="d.last_error" class="w-full truncate text-danger-fg">
                {{ d.last_error }}
              </span>
              <BaseButton
                v-if="d.status !== 'success'"
                variant="ghost"
                size="sm"
                class="ml-auto"
                @click="retry.mutate(d.id)"
              >
                Reenviar agora
              </BaseButton>
            </li>
          </ul>
        </div>
      </li>
    </ul>
  </div>
</template>
