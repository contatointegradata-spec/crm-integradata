<script setup>
/** API Keys para o n8n, scripts e MCP: `Authorization: Bearer crm_...`. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { apiKeysApi } from '@/lib/crm'
import { errorMessage, formatDateTime, timeAgo } from '@/lib/format'

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const { data: keys, isPending } = useQuery({ queryKey: ['api-keys'], queryFn: apiKeysApi.list })

const name = ref('')
const canWrite = ref(true)
const created = ref(null)

const create = useMutation({
  mutationFn: () =>
    apiKeysApi.create({ name: name.value, scopes: canWrite.value ? ['read', 'write'] : ['read'] }),
  onSuccess: (key) => {
    created.value = key
    name.value = ''
    qc.invalidateQueries({ queryKey: ['api-keys'] })
  },
  onError: (err) => toast.error(errorMessage(err)),
})
const revoke = useMutation({
  mutationFn: (id) => apiKeysApi.revoke(id),
  onSuccess: () => qc.invalidateQueries({ queryKey: ['api-keys'] }),
  onError: (err) => toast.error(errorMessage(err)),
})
async function askRevoke(key) {
  const ok = await confirm({
    title: `Revogar a chave “${key.name}”?`,
    message: 'Tudo que usa esta chave para de funcionar na hora.',
    confirmLabel: 'Revogar',
    danger: true,
  })
  if (ok) revoke.mutate(key.id)
}
</script>

<template>
  <div>
    <p class="mb-4 text-sm text-muted">
      Use no n8n (nó HTTP Request) para ler e atualizar contatos, oportunidades e tarefas pela API:
      header <code>Authorization: Bearer &lt;chave&gt;</code>. A documentação está em
      <a href="/docs" target="_blank" rel="noopener" class="underline">/docs</a>.
    </p>

    <form
      class="mb-5 flex flex-wrap items-end gap-3"
      @submit.prevent="name.trim() && create.mutate()"
    >
      <label class="min-w-56 flex-1">
        <span class="mb-1.5 block text-[13px] text-muted">Nome da chave</span>
        <input
          v-model="name"
          type="text"
          maxlength="100"
          placeholder="Ex.: n8n produção"
          class="h-9 w-full rounded-md border border-border px-3 text-sm font-light focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
        />
      </label>
      <BaseCheckbox v-model="canWrite" label="Pode alterar dados" class="h-9" />
      <BaseButton type="submit" :loading="create.isPending.value">Criar chave</BaseButton>
    </form>

    <div v-if="created" class="mb-5 space-y-3 rounded-lg border border-warning bg-warning-soft p-4">
      <p class="text-sm text-warning-fg">
        Copie a chave agora: por segurança ela não aparece de novo.
      </p>
      <SecretBox :label="`Chave “${created.name}”`" :value="created.key" />
      <BaseButton variant="secondary" size="sm" @click="created = null">Pronto, copiei</BaseButton>
    </div>

    <p v-if="isPending" class="text-sm text-muted">Carregando…</p>
    <ul v-else class="divide-y divide-border rounded-lg border border-border">
      <li v-for="k in keys" :key="k.id" class="flex flex-wrap items-center gap-3 px-4 py-3">
        <div class="min-w-0 flex-1">
          <p class="flex items-center gap-2 text-sm">
            {{ k.name }}
            <StatusBadge v-if="k.revoked_at" tone="danger">Revogada</StatusBadge>
            <StatusBadge v-else :tone="k.scopes.includes('write') ? 'brand' : 'neutral'">
              {{ k.scopes.includes('write') ? 'Leitura e escrita' : 'Só leitura' }}
            </StatusBadge>
          </p>
          <p class="mt-0.5 text-xs text-muted">
            <code>crm_{{ k.prefix }}_…</code> · criada {{ timeAgo(k.created_at) }}
            <span v-if="k.created_by"> por {{ k.created_by.name }}</span> ·
            <span :title="k.last_used_at ? formatDateTime(k.last_used_at) : ''">
              {{ k.last_used_at ? `usada ${timeAgo(k.last_used_at)}` : 'nunca usada' }}
            </span>
          </p>
        </div>
        <BaseButton v-if="!k.revoked_at" variant="ghost" size="sm" @click="askRevoke(k)">
          Revogar
        </BaseButton>
      </li>
      <li v-if="!keys?.length" class="px-4 py-8 text-center text-sm text-muted">
        Nenhuma chave criada.
      </li>
    </ul>
  </div>
</template>
