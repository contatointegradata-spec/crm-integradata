<script setup>
/**
 * Visão geral das integrações. Cada card diz o estado e leva para onde se configura.
 * Conectores ainda não ativos aparecem como "Em breve" (briefing, seção 5).
 */
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

import StatusBadge from '@/components/ui/StatusBadge.vue'
import MetaSettings from '@/features/marketing/MetaSettings.vue'
import { captureApi, marketingApi, webhooksApi } from '@/lib/crm'

const sources = useQuery({ queryKey: ['capture', 'sources'], queryFn: captureApi.sources })
const hooks = useQuery({ queryKey: ['webhooks'], queryFn: webhooksApi.list })
const meta = useQuery({ queryKey: ['marketing', 'connection'], queryFn: marketingApi.connection })

const n8n = computed(() => {
  const s = sources.data.value?.filter((x) => x.is_active).length ?? 0
  const h = hooks.data.value?.filter((x) => x.is_active).length ?? 0
  return { active: s + h > 0, detail: `${s} fonte(s) de captura · ${h} webhook(s) de saída` }
})

const cards = computed(() => [
  {
    key: 'n8n',
    name: 'n8n',
    description: 'Leads entram pela Captura; eventos do CRM saem pelos webhooks assinados.',
    status: n8n.value.active ? 'Conectado' : 'Não configurado',
    tone: n8n.value.active ? 'success' : 'neutral',
    detail: n8n.value.detail,
    links: [
      { label: 'Fontes de captura', to: { name: 'capture' } },
      { label: 'Webhooks de saída', to: { name: 'settings', query: { secao: 'webhooks' } } },
      { label: 'API Keys', to: { name: 'settings', query: { secao: 'api' } } },
    ],
  },
  {
    key: 'meta',
    name: 'Meta (Facebook e Instagram)',
    description: 'Campanhas, métricas, publicações e Lead Ads direto no CRM (menu Marketing).',
    status: meta.data.value?.connected
      ? meta.data.value.status === 'connected'
        ? 'Conectada'
        : 'Com erro'
      : 'Não conectada',
    tone: meta.data.value?.connected
      ? meta.data.value.status === 'connected'
        ? 'success'
        : 'danger'
      : 'neutral',
    detail: meta.data.value?.ad_account_name
      ? `${meta.data.value.ad_account_name} · ${meta.data.value.page_name ?? 'sem Página'}`
      : 'Conexão por System User do Business Manager (configure abaixo).',
    links: [{ label: 'Abrir Marketing', to: { name: 'marketing-dashboard' } }],
  },
  {
    key: 'whatsapp',
    name: 'WhatsApp (Evolution API)',
    description: 'Mensagens na timeline do contato e envio pelo CRM.',
    status: 'Em breve',
    tone: 'neutral',
    detail: 'Hoje o atendimento automático roda no n8n.',
    links: [],
  },
  {
    key: 'google',
    name: 'Google (Agenda, Gmail, Sheets, Places)',
    description: 'Reuniões na agenda, e-mails na timeline e busca de leads (Fase 4).',
    status: 'Em breve',
    tone: 'neutral',
    detail: '',
    links: [],
  },
])
</script>

<template>
  <ul class="grid gap-3 sm:grid-cols-2">
    <li v-for="c in cards" :key="c.key" class="card flex flex-col gap-2 p-4">
      <div class="flex items-start justify-between gap-3">
        <p class="text-[15px]">{{ c.name }}</p>
        <StatusBadge :tone="c.tone">{{ c.status }}</StatusBadge>
      </div>
      <p class="text-sm text-muted">{{ c.description }}</p>
      <p v-if="c.detail" class="text-xs text-muted">{{ c.detail }}</p>
      <div v-if="c.links.length" class="mt-auto flex flex-wrap gap-x-4 gap-y-1 pt-1 text-sm">
        <RouterLink
          v-for="l in c.links"
          :key="l.label"
          :to="l.to"
          class="text-brand-fg underline-offset-2 hover:underline"
        >
          {{ l.label }}
        </RouterLink>
      </div>
    </li>
  </ul>

  <section aria-labelledby="meta-title" class="mt-8">
    <h3 id="meta-title" class="mb-3 text-[15px] font-normal">Meta (Facebook e Instagram)</h3>
    <MetaSettings />
  </section>
</template>
