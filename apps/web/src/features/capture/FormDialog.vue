<script setup>
/** Criar/editar formulário embutível: campos, textos, fonte de captura e aparência. */
import { useMutation } from '@tanstack/vue-query'
import { computed, reactive, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import { useToast } from '@/composables/useToast'
import { formsApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  form: { type: Object, default: null },
  sources: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'saved'])
const toast = useToast()

// Campos possíveis, na ordem em que aparecem no formulário.
const FIELD_DEFS = [
  { key: 'name', label: 'Nome', fixed: true },
  { key: 'phone', label: 'WhatsApp' },
  { key: 'email', label: 'E-mail' },
  { key: 'company', label: 'Empresa' },
  { key: 'business_type', label: 'Tipo de negócio' },
  { key: 'message', label: 'Como podemos ajudar?' },
]

const state = reactive({})
function reset() {
  const f = props.form
  const current = Object.fromEntries((f?.fields ?? []).map((x) => [x.key, x]))
  const defaults = f ? {} : { name: true, phone: true, email: true, message: true }
  Object.assign(state, {
    name: f?.name ?? '',
    slug: f?.slug ?? '',
    source_id: f?.source?.id ?? props.sources[0]?.id ?? '',
    title: f?.title ?? '',
    description: f?.description ?? '',
    submit_label: f?.submit_label ?? 'Enviar',
    success_message: f?.success_message ?? 'Recebemos seus dados. Em breve entraremos em contato.',
    redirect_url: f?.redirect_url ?? '',
    accent_color: f?.accent_color ?? '#111827',
    is_active: f?.is_active ?? true,
    fields: FIELD_DEFS.map((d) => ({
      key: d.key,
      enabled: d.fixed || !!current[d.key] || !!defaults[d.key],
      label: current[d.key]?.label ?? d.label,
      required: d.fixed || (current[d.key]?.required ?? d.key === 'phone'),
      options: (current[d.key]?.options ?? []).join(', '),
      fixed: !!d.fixed,
    })),
  })
}
watch(
  () => props.open,
  (o) => o && reset(),
  { immediate: true },
)

const sourceOptions = computed(() => props.sources.map((s) => ({ value: s.id, label: s.name })))

function body() {
  const fields = state.fields
    .filter((f) => f.enabled)
    .map((f) => ({
      key: f.key,
      label: f.label.trim() || f.key,
      required: f.required,
      ...(f.key === 'business_type' && f.options.trim()
        ? {
            options: f.options
              .split(',')
              .map((o) => o.trim())
              .filter(Boolean),
          }
        : {}),
    }))
  const out = {
    name: state.name,
    source_id: state.source_id,
    title: state.title || null,
    description: state.description || null,
    submit_label: state.submit_label,
    success_message: state.success_message,
    redirect_url: state.redirect_url || null,
    accent_color: state.accent_color,
    is_active: state.is_active,
    fields,
  }
  if (!props.form) out.slug = state.slug
  return out
}

const save = useMutation({
  mutationFn: () => (props.form ? formsApi.update(props.form.id, body()) : formsApi.create(body())),
  onSuccess: (saved) => emit('saved', saved),
  onError: (err) => toast.error(errorMessage(err)),
})
</script>

<template>
  <BaseDialog
    :open="open"
    :title="form ? 'Editar formulário' : 'Novo formulário'"
    width="max-w-2xl"
    @close="emit('close')"
  >
    <form class="space-y-5" @submit.prevent="save.mutate()">
      <div class="grid gap-4 sm:grid-cols-2">
        <BaseInput v-model="state.name" label="Nome interno" maxlength="100" required />
        <BaseInput
          v-model="state.slug"
          label="Identificador (na URL)"
          placeholder="contato-site"
          pattern="[a-z0-9]+(-[a-z0-9]+)*"
          :disabled="!!form"
          :hint="form ? 'Não muda depois de criado.' : 'Letras minúsculas, números e hífen.'"
          required
        />
        <BaseSelect
          v-model="state.source_id"
          label="Fonte de captura (regras do lead)"
          :options="sourceOptions"
          required
        />
        <BaseInput v-model="state.title" label="Título exibido" maxlength="150" />
      </div>
      <BaseTextarea v-model="state.description" label="Texto de apoio" :rows="2" />

      <fieldset>
        <legend class="mb-2 text-[13px] text-muted">Campos</legend>
        <ul class="divide-y divide-border rounded-lg border border-border">
          <li
            v-for="f in state.fields"
            :key="f.key"
            class="grid items-center gap-3 px-3 py-2 sm:grid-cols-[120px_1fr_110px]"
          >
            <BaseCheckbox
              v-model="f.enabled"
              :disabled="f.fixed"
              :label="f.key === 'name' ? 'Nome' : FIELD_DEFS.find((d) => d.key === f.key).label"
            />
            <div class="space-y-2">
              <BaseInput
                v-model="f.label"
                :aria-label="`Rótulo do campo ${f.key}`"
                :disabled="!f.enabled"
              />
              <BaseInput
                v-if="f.key === 'business_type' && f.enabled"
                v-model="f.options"
                aria-label="Opções do tipo de negócio"
                placeholder="Opções separadas por vírgula (vazio = texto livre)"
              />
            </div>
            <BaseCheckbox
              v-model="f.required"
              :disabled="!f.enabled || f.fixed"
              label="Obrigatório"
            />
          </li>
        </ul>
        <p class="mt-1.5 text-xs text-muted">Inclua pelo menos WhatsApp ou E-mail.</p>
      </fieldset>

      <div class="grid gap-4 sm:grid-cols-2">
        <BaseInput v-model="state.submit_label" label="Texto do botão" maxlength="60" required />
        <BaseInput
          v-model="state.redirect_url"
          label="Redirecionar após envio (opcional)"
          type="url"
          placeholder="https://seusite.com/obrigado"
        />
      </div>
      <BaseTextarea
        v-model="state.success_message"
        label="Mensagem de sucesso"
        :rows="2"
        maxlength="300"
      />
      <div class="flex flex-wrap items-center gap-6">
        <label class="inline-flex items-center gap-2 text-sm">
          <input
            v-model="state.accent_color"
            type="color"
            class="size-8 rounded border border-border"
          />
          Cor do botão
        </label>
        <BaseCheckbox v-model="state.is_active" label="Ativo (aceita envios)" />
      </div>

      <div class="flex justify-end gap-2 border-t border-border pt-4">
        <BaseButton type="button" variant="ghost" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="save.isPending.value">Salvar</BaseButton>
      </div>
    </form>
  </BaseDialog>
</template>
