<script setup>
/**
 * Pixel da Meta e Conversions API.
 * - Pixel: escolher (ou criar) o da conta de anúncios e copiar o código para o site.
 * - Conversions API: o CRM avisa a Meta quando um lead entra, é qualificado ou vira venda,
 *   para as campanhas de Leads/Vendas otimizarem pelo que realmente deu resultado.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Crosshair, Plus, Send } from 'lucide-vue-next'
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useToast } from '@/composables/useToast'
import { fmtInt } from '@/features/marketing/constants'
import { useMarketingAccounts } from '@/composables/useMarketingAccounts'
import { marketingApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'
import { useAuthStore } from '@/stores/auth'

const EVENT_LABEL = { Lead: 'Lead', QualifiedLead: 'Lead qualificado', Purchase: 'Compra' }
const STATUS = {
  pending: { label: 'Na fila', tone: 'info' },
  sent: { label: 'Enviado', tone: 'success' },
  failed: { label: 'Falhou', tone: 'danger' },
}

const toast = useToast()
const qc = useQueryClient()
const auth = useAuthStore()
const isAdmin = computed(() => auth.user?.role === 'admin')
const onError = (err) => toast.error(errorMessage(err))

const conn = useQuery({ queryKey: ['marketing', 'connection'], queryFn: marketingApi.connection })
const pixel = useQuery({
  queryKey: ['marketing', 'pixel'],
  queryFn: marketingApi.pixel,
  enabled: () => !!conn.data.value?.ad_account_id,
})
const pixels = useQuery({
  queryKey: ['marketing', 'pixels'],
  queryFn: marketingApi.pixels,
  enabled: () => !!conn.data.value?.ad_account_id && isAdmin.value,
})

const form = reactive({ pixel_id: null, capi_enabled: false, capi_test_code: '' })
watch(
  () => pixel.data.value,
  (p) =>
    p &&
    Object.assign(form, {
      pixel_id: p.pixel_id ?? null,
      capi_enabled: p.capi_enabled,
      capi_test_code: p.capi_test_code ?? '',
    }),
  { immediate: true },
)
const pixelOptions = computed(() =>
  (pixels.data.value ?? []).map((p) => ({
    value: p.id,
    label: `${p.name} (${p.id})${p.last_fired_time ? '' : ' · nunca disparou'}`,
  })),
)
const refresh = () => {
  qc.invalidateQueries({ queryKey: ['marketing', 'pixel'] })
  qc.invalidateQueries({ queryKey: ['marketing', 'connection'] })
}

const save = useMutation({
  mutationFn: () =>
    marketingApi.updatePixel({
      pixel_id: form.pixel_id || null,
      pixel_name: (pixels.data.value ?? []).find((p) => p.id === form.pixel_id)?.name ?? null,
      capi_enabled: form.capi_enabled,
      capi_test_code: form.capi_test_code || null,
    }),
  onSuccess: (data) => {
    qc.setQueryData(['marketing', 'pixel'], data)
    refresh()
    toast.success('Pixel salvo')
  },
  onError,
})
const newName = ref('Pixel do site')
const createPixel = useMutation({
  mutationFn: () => marketingApi.createPixel(newName.value),
  onSuccess: (data) => {
    qc.setQueryData(['marketing', 'pixel'], data)
    qc.invalidateQueries({ queryKey: ['marketing', 'pixels'] })
    refresh()
    toast.success('Pixel criado na Meta')
  },
  onError,
})
const test = useMutation({
  mutationFn: marketingApi.testPixel,
  onSuccess: (r) =>
    toast.success(`Meta recebeu ${r.events_received} evento(s). Confira em “Testar eventos”.`),
  onError,
})
// Conta escolhida no topo (Integradata ou cliente de tráfego)
const { isHouse, connectRoute } = useMarketingAccounts()
</script>

<template>
  <div class="page">
    <header class="mb-6">
      <h1 class="page-title">Pixel e conversões</h1>
      <p class="mt-1 max-w-2xl text-sm text-muted">
        O pixel mede o que acontece no site. A Conversions API manda para a Meta o que acontece no
        CRM (lead, lead qualificado e venda), para os anúncios de Leads e Vendas aprenderem com
        resultado de verdade.
      </p>
    </header>

    <div v-if="conn.isPending.value"><SkeletonBlock class="h-40" /></div>
    <div v-else-if="!conn.data.value?.ad_account_id" class="card">
      <EmptyState
        :icon="Crosshair"
        title="Conecte a conta de anúncios"
        description="O pixel pertence à conta de anúncios da Meta."
      >
        <RouterLink
          :to="connectRoute"
          class="inline-flex h-9 items-center rounded-md bg-brand px-4 text-sm text-white hover:bg-brand-hover"
        >
          Conectar a Meta
        </RouterLink>
      </EmptyState>
    </div>
    <div v-else class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div class="space-y-6">
        <p v-if="!isHouse" class="text-sm text-muted">
          Conta de cliente: escolha o pixel para as campanhas de site. A Conversions API do CRM só
          vale para a Integradata (o funil do CRM é o seu).
        </p>
        <section class="card space-y-4 p-5">
          <h2 class="font-medium">1. Pixel</h2>
          <template v-if="isAdmin">
            <BaseSelect
              v-model="form.pixel_id"
              label="Pixel da conta de anúncios"
              :options="pixelOptions"
              placeholder="Nenhum"
            />
            <div class="flex flex-wrap items-end gap-2">
              <BaseInput v-model="newName" label="Ou crie um novo" class="min-w-56 flex-1" />
              <BaseButton
                variant="secondary"
                :loading="createPixel.isPending.value"
                @click="createPixel.mutate()"
              >
                <Plus class="size-4" aria-hidden="true" /> Criar pixel
              </BaseButton>
            </div>
            <BaseButton v-if="!isHouse" :loading="save.isPending.value" @click="save.mutate()">
              Salvar pixel
            </BaseButton>
          </template>
          <p v-else class="text-sm">
            {{ pixel.data.value?.pixel_name ?? 'Nenhum pixel escolhido' }}
          </p>
          <div v-if="pixel.data.value?.snippet">
            <SecretBox
              label="Código para colar no <head> do site"
              :value="pixel.data.value.snippet"
              hint="Cole em todas as páginas (ou no tema do site). Ele registra as visitas (PageView)."
            />
          </div>
        </section>

        <section v-if="isHouse" class="card space-y-4 p-5">
          <h2 class="font-medium">2. Conversions API (eventos do CRM)</h2>
          <ul class="list-disc space-y-1 pl-5 text-sm text-muted">
            <li>
              <span class="text-fg">Lead</span>: quando um lead entra (site, formulário, Lead Ads).
            </li>
            <li>
              <span class="text-fg">Lead qualificado</span>: quando o lead chega na etapa
              Qualificado.
            </li>
            <li>
              <span class="text-fg">Compra</span>: quando a oportunidade é ganha, com o valor.
            </li>
          </ul>
          <p class="text-xs text-muted">
            Vão só dados em hash (SHA-256): e-mail, telefone, nome, cidade e UF. Contatos com
            opt-out (LGPD) nunca são enviados. Leads do Lead Ads vão com o ID do lead da Meta.
          </p>
          <template v-if="isAdmin">
            <BaseCheckbox
              v-model="form.capi_enabled"
              :disabled="!form.pixel_id"
              label="Enviar os eventos do CRM para este pixel"
            />
            <BaseInput
              v-model="form.capi_test_code"
              label="Código de teste (opcional)"
              placeholder="TEST12345"
            />
            <p class="-mt-2 text-xs text-muted">
              Gerenciador de Eventos › seu pixel › Testar eventos. Com o código, os eventos aparecem
              lá na hora; apague depois de testar.
            </p>
            <div class="flex flex-wrap gap-2">
              <BaseButton :loading="save.isPending.value" @click="save.mutate()">Salvar</BaseButton>
              <BaseButton
                variant="secondary"
                :disabled="!pixel.data.value?.capi_test_code"
                :loading="test.isPending.value"
                @click="test.mutate()"
              >
                <Send class="size-4" aria-hidden="true" /> Enviar evento de teste
              </BaseButton>
            </div>
          </template>
        </section>
      </div>

      <aside v-if="isHouse" class="card h-fit space-y-4 p-5">
        <h2 class="font-medium">Envios</h2>
        <dl class="grid grid-cols-3 gap-2 text-center">
          <div>
            <dt class="text-xs text-muted">Na fila</dt>
            <dd class="text-lg tabular-nums">{{ fmtInt(pixel.data.value?.pending) }}</dd>
          </div>
          <div>
            <dt class="text-xs text-muted">Enviados</dt>
            <dd class="text-lg tabular-nums">{{ fmtInt(pixel.data.value?.sent) }}</dd>
          </div>
          <div>
            <dt class="text-xs text-muted">Falharam</dt>
            <dd class="text-lg tabular-nums">{{ fmtInt(pixel.data.value?.failed) }}</dd>
          </div>
        </dl>
        <p v-if="pixel.data.value?.last_sent_at" class="text-xs text-muted">
          Último envio: {{ formatDateTime(pixel.data.value.last_sent_at) }}
        </p>
        <ul v-if="pixel.data.value?.recent?.length" class="divide-y divide-border text-sm">
          <li
            v-for="(e, i) in pixel.data.value.recent"
            :key="i"
            class="flex items-center justify-between gap-2 py-2"
          >
            <span>
              {{ EVENT_LABEL[e.event_name] ?? e.event_name }}
              <span class="block text-xs text-muted">{{ formatDateTime(e.created_at) }}</span>
              <span v-if="e.last_error" class="block text-xs text-danger-fg">{{
                e.last_error
              }}</span>
            </span>
            <StatusBadge :tone="STATUS[e.status]?.tone ?? 'neutral'">
              {{ STATUS[e.status]?.label ?? e.status }}
            </StatusBadge>
          </li>
        </ul>
        <p v-else class="text-sm text-muted">Nenhum evento ainda.</p>
      </aside>
    </div>
  </div>
</template>
