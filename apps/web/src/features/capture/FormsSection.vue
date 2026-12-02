<script setup>
/**
 * Formulários embutíveis: cada envio entra pela fonte de captura escolhida (dedup, oportunidade,
 * tarefa e webhooks iguais aos do site). Para usar, cole o código de embed na página.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Code2, ExternalLink, FileText, Pencil, Plus, Trash2 } from 'lucide-vue-next'
import { ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SecretBox from '@/components/ui/SecretBox.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import FormDialog from '@/features/capture/FormDialog.vue'
import { formsApi } from '@/lib/crm'
import { errorMessage, timeAgo } from '@/lib/format'

defineProps({ sources: { type: Array, default: () => [] } })

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const forms = useQuery({ queryKey: ['forms'], queryFn: () => formsApi.list() })

const editing = ref(null)
const dialogOpen = ref(false)
const embedOf = ref(null)

function openDialog(form = null) {
  editing.value = form
  dialogOpen.value = true
}
function onSaved(saved) {
  dialogOpen.value = false
  qc.invalidateQueries({ queryKey: ['forms'] })
  toast.success('Formulário salvo')
  if (!editing.value) embedOf.value = saved
}

const remove = useMutation({
  mutationFn: (id) => formsApi.remove(id),
  onSuccess: () => qc.invalidateQueries({ queryKey: ['forms'] }),
  onError: (err) => toast.error(errorMessage(err)),
})
async function askRemove(form) {
  const ok = await confirm({
    title: `Excluir o formulário “${form.name}”?`,
    message: 'Sites que usam o código de embed deixam de exibir o formulário.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(form.id)
}
</script>

<template>
  <section aria-labelledby="forms-title" class="mb-10">
    <div class="mb-3 flex items-center justify-between gap-3">
      <h2 id="forms-title" class="text-[15px] font-normal">Formulários</h2>
      <BaseButton size="sm" variant="secondary" :disabled="!sources.length" @click="openDialog()">
        <Plus class="size-4" aria-hidden="true" />
        Novo formulário
      </BaseButton>
    </div>

    <p v-if="forms.isPending.value" class="text-sm text-muted">Carregando…</p>
    <div v-else-if="!forms.data.value?.length" class="card">
      <EmptyState
        :icon="FileText"
        title="Nenhum formulário"
        :description="
          sources.length
            ? 'Crie um formulário e cole o código em qualquer site (WordPress, landing page...).'
            : 'Crie primeiro uma fonte de captura: o formulário usa as regras dela.'
        "
      />
    </div>
    <ul v-else class="divide-y divide-border rounded-lg border border-border">
      <li
        v-for="f in forms.data.value"
        :key="f.id"
        class="flex flex-wrap items-center gap-3 px-4 py-3 text-sm"
      >
        <div class="min-w-0 flex-1">
          <p class="flex items-center gap-2">
            {{ f.name }}
            <StatusBadge :tone="f.is_active ? 'success' : 'neutral'">
              {{ f.is_active ? 'Ativo' : 'Desativado' }}
            </StatusBadge>
          </p>
          <p class="text-xs text-muted">
            Fonte: {{ f.source?.name ?? '—' }} · {{ f.submissions }} envio(s)
            <template v-if="f.last_submission_at">
              · último {{ timeAgo(f.last_submission_at) }}</template
            >
          </p>
        </div>
        <div class="flex items-center gap-1">
          <BaseButton size="sm" variant="ghost" @click="embedOf = f">
            <Code2 class="size-4" aria-hidden="true" />
            Código
          </BaseButton>
          <a
            :href="f.page_url"
            target="_blank"
            rel="noopener"
            class="rounded-md p-2 text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-fg"
            :aria-label="`Abrir o formulário ${f.name}`"
          >
            <ExternalLink class="size-4" aria-hidden="true" />
          </a>
          <button
            type="button"
            class="rounded-md p-2 text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-fg"
            :aria-label="`Editar ${f.name}`"
            @click="openDialog(f)"
          >
            <Pencil class="size-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="rounded-md p-2 text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-danger-fg"
            :aria-label="`Excluir ${f.name}`"
            @click="askRemove(f)"
          >
            <Trash2 class="size-4" aria-hidden="true" />
          </button>
        </div>
      </li>
    </ul>

    <FormDialog
      :open="dialogOpen"
      :form="editing"
      :sources="sources"
      @close="dialogOpen = false"
      @saved="onSaved"
    />

    <BaseDialog
      :open="!!embedOf"
      :title="`Usar “${embedOf?.name}” no site`"
      width="max-w-xl"
      @close="embedOf = null"
    >
      <div v-if="embedOf" class="space-y-4">
        <SecretBox
          label="Código de embed"
          :value="embedOf.embed_html"
          hint="Cole no HTML da página, onde o formulário deve aparecer. A altura se ajusta sozinha e as UTMs da página são enviadas junto."
        />
        <SecretBox
          label="Link direto"
          :value="embedOf.page_url"
          hint="Também funciona sozinho (ex.: link na bio) ou num iframe."
        />
      </div>
    </BaseDialog>
  </section>
</template>
