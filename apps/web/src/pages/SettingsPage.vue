<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import StatusBadge from '@/components/ui/StatusBadge.vue'
import CustomFieldsSettings from '@/features/custom-fields/CustomFieldsSettings.vue'
import TemplatesSettings from '@/features/contracts/TemplatesSettings.vue'
import ApiKeysSettings from '@/features/integrations/ApiKeysSettings.vue'
import WebhooksSettings from '@/features/integrations/WebhooksSettings.vue'
import PipelinesSettings from '@/features/pipeline/PipelinesSettings.vue'
import TagsSettings from '@/features/tags/TagsSettings.vue'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const SECTIONS = [
  { key: 'tags', label: 'Tags' },
  { key: 'campos', label: 'Campos personalizados' },
  { key: 'perfil', label: 'Perfil' },
  { key: 'pipelines', label: 'Pipelines e etapas' },
  { key: 'contratos', label: 'Templates de contrato' },
  { key: 'api', label: 'API Keys' },
  { key: 'webhooks', label: 'Webhooks de saída' },
  { key: 'integracoes', label: 'Integrações', phase: 3 },
  { key: 'auditoria', label: 'Log de auditoria', phase: 3 },
]
const current = computed(() => SECTIONS.find((s) => s.key === route.query.secao) ?? SECTIONS[0])
</script>

<template>
  <div class="page">
    <header class="mb-6">
      <h1 class="page-title">Configurações</h1>
    </header>
    <div class="grid gap-8 md:grid-cols-[220px_1fr]">
      <nav aria-label="Seções das configurações">
        <ul class="flex gap-1 overflow-x-auto md:flex-col">
          <li v-for="s in SECTIONS" :key="s.key">
            <button
              type="button"
              class="flex w-full items-center justify-between gap-2 whitespace-nowrap rounded-md px-3 py-2 text-left text-sm transition-colors duration-fast"
              :class="
                current.key === s.key
                  ? 'bg-brand-soft text-brand-fg'
                  : 'text-muted hover:bg-surface-muted hover:text-fg'
              "
              :aria-current="current.key === s.key ? 'page' : undefined"
              @click="router.replace({ query: { secao: s.key } })"
            >
              {{ s.label }}
              <StatusBadge v-if="s.phase">Fase {{ s.phase }}</StatusBadge>
            </button>
          </li>
        </ul>
      </nav>

      <section
        :aria-label="current.label"
        class="min-w-0"
        :class="current.key === 'contratos' ? 'max-w-5xl' : 'max-w-3xl'"
      >
        <h2 class="mb-4 text-lg font-light">{{ current.label }}</h2>
        <TagsSettings v-if="current.key === 'tags'" />
        <CustomFieldsSettings v-else-if="current.key === 'campos'" />
        <PipelinesSettings v-else-if="current.key === 'pipelines'" />
        <TemplatesSettings v-else-if="current.key === 'contratos'" />
        <ApiKeysSettings v-else-if="current.key === 'api'" />
        <WebhooksSettings v-else-if="current.key === 'webhooks'" />
        <dl v-else-if="current.key === 'perfil'" class="space-y-3 text-sm">
          <div class="flex gap-4">
            <dt class="w-32 text-muted">Nome</dt>
            <dd>{{ auth.user?.name }}</dd>
          </div>
          <div class="flex gap-4">
            <dt class="w-32 text-muted">E-mail</dt>
            <dd>{{ auth.user?.email }}</dd>
          </div>
          <div class="flex gap-4">
            <dt class="w-32 text-muted">Papel</dt>
            <dd>{{ auth.user?.role === 'admin' ? 'Administrador' : 'Membro' }}</dd>
          </div>
          <p class="pt-2 text-xs text-muted">
            Troca de senha pela tela: Fase 3. Por enquanto, use
            <code>make create-admin</code> na VPS.
          </p>
        </dl>
        <p
          v-else
          class="rounded-lg border border-dashed border-border-strong p-6 text-sm text-muted"
        >
          Esta seção chega na Fase {{ current.phase }}.
        </p>
      </section>
    </div>
  </div>
</template>
