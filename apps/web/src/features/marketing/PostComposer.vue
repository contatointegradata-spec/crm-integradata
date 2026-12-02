<script setup>
/** Criar/editar publicação: canais, texto, imagens e quando publicar (agora, agendar, rascunho). */
import { useMutation } from '@tanstack/vue-query'
import { computed, reactive, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import { useToast } from '@/composables/useToast'
import ImagePicker from '@/features/marketing/ImagePicker.vue'
import { marketingApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  post: { type: Object, default: null },
  connection: { type: Object, default: null },
})
const emit = defineEmits(['close', 'saved'])
const toast = useToast()
const IG_MAX = 2200

const form = reactive({ caption: '', media: [], facebook: true, instagram: true, when: '' })
function pad(n) {
  return String(n).padStart(2, '0')
}
function localInput(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}
watch(
  () => props.open,
  (o) => {
    if (!o) return
    const p = props.post
    Object.assign(form, {
      caption: p?.caption ?? '',
      media: p?.media ?? [],
      facebook: p ? p.channels.includes('facebook') : true,
      instagram: p ? p.channels.includes('instagram') : !!props.connection?.ig_user_id,
      when: localInput(p?.scheduled_at),
    })
  },
  { immediate: true },
)

const channels = computed(() =>
  [form.facebook && 'facebook', form.instagram && 'instagram'].filter(Boolean),
)
const problems = computed(() => {
  const out = []
  if (!channels.value.length) out.push('Escolha pelo menos um canal.')
  if (form.instagram && !form.media.length) out.push('O Instagram precisa de imagem.')
  if (form.instagram && form.caption.length > IG_MAX)
    out.push('Legenda do Instagram: até 2.200 caracteres.')
  if (form.instagram && form.media.some((m) => !m.instagram_ok))
    out.push('Alguma imagem está fora da proporção aceita pelo Instagram (4:5 a 1,91:1).')
  if (!form.caption.trim() && !form.media.length) out.push('Escreva um texto ou escolha imagens.')
  return out
})

const save = useMutation({
  mutationFn: (action) => {
    const body = {
      caption: form.caption,
      media_ids: form.media.map((m) => m.id),
      channels: channels.value,
      action,
      scheduled_at: action === 'schedule' && form.when ? new Date(form.when).toISOString() : null,
    }
    return props.post ? marketingApi.updatePost(props.post.id, body) : marketingApi.createPost(body)
  },
  onSuccess: (post) => {
    const msg = {
      draft: 'Rascunho salvo',
      scheduled: 'Publicação agendada',
      published: 'Publicado!',
      partial: 'Publicado em parte: veja o erro no card',
      error: 'Não foi possível publicar: veja o erro no card',
    }[post.status]
    if (['partial', 'error'].includes(post.status)) toast.error(msg)
    else toast.success(msg ?? 'Salvo')
    emit('saved', post)
  },
  onError: (err) => toast.error(errorMessage(err)),
})
</script>

<template>
  <BaseDialog
    :open="open"
    :title="post ? 'Editar publicação' : 'Nova publicação'"
    width="max-w-3xl"
    @close="emit('close')"
  >
    <div class="grid gap-6 md:grid-cols-[1fr_280px]">
      <div class="space-y-4">
        <fieldset>
          <legend class="mb-2 text-[13px] text-muted">Publicar em</legend>
          <div class="flex flex-wrap gap-6">
            <BaseCheckbox
              v-model="form.facebook"
              :label="`Facebook${connection?.page_name ? ` (${connection.page_name})` : ''}`"
            />
            <BaseCheckbox
              v-model="form.instagram"
              :disabled="!connection?.ig_user_id"
              :label="
                connection?.ig_username ? `Instagram (@${connection.ig_username})` : 'Instagram'
              "
            />
          </div>
        </fieldset>
        <div>
          <BaseTextarea v-model="form.caption" label="Texto / legenda" :rows="7" />
          <p
            class="mt-1 text-right text-xs"
            :class="
              form.instagram && form.caption.length > IG_MAX ? 'text-danger-fg' : 'text-muted'
            "
          >
            {{ form.caption.length }}{{ form.instagram ? ` / ${IG_MAX}` : '' }}
          </p>
        </div>
        <ImagePicker
          v-model="form.media"
          :max="10"
          :instagram="form.instagram"
          label="Imagens (2 ou mais viram carrossel)"
        />
        <BaseInput v-model="form.when" label="Agendar para (opcional)" type="datetime-local" />
        <ul v-if="problems.length" class="space-y-1 text-sm text-danger-fg" role="alert">
          <li v-for="p in problems" :key="p">{{ p }}</li>
        </ul>
      </div>

      <!-- Prévia simples (aproximada) -->
      <aside aria-label="Prévia" class="rounded-lg border border-border bg-surface p-3 text-sm">
        <p class="mb-2 text-xs text-muted">Prévia aproximada</p>
        <div class="overflow-hidden rounded-md border border-border bg-bg">
          <p class="px-3 py-2 text-xs font-medium">
            {{ connection?.ig_username ?? connection?.page_name ?? 'Sua página' }}
          </p>
          <img
            v-if="form.media.length"
            :src="form.media[0].url"
            alt=""
            class="aspect-square w-full object-cover"
          />
          <p v-if="form.media.length > 1" class="px-3 pt-1 text-xs text-muted">
            Carrossel · {{ form.media.length }} imagens
          </p>
          <p class="whitespace-pre-wrap break-words px-3 py-2 text-xs">
            {{ form.caption || 'Seu texto aparece aqui…' }}
          </p>
        </div>
      </aside>
    </div>

    <div class="mt-6 flex flex-wrap justify-end gap-2 border-t border-border pt-4">
      <BaseButton
        variant="ghost"
        :disabled="save.isPending.value || !channels.length"
        @click="save.mutate('draft')"
      >
        Salvar rascunho
      </BaseButton>
      <BaseButton
        variant="secondary"
        :disabled="!form.when || problems.length > 0"
        :loading="save.isPending.value && save.variables.value === 'schedule'"
        @click="save.mutate('schedule')"
      >
        Agendar
      </BaseButton>
      <BaseButton
        :disabled="problems.length > 0"
        :loading="save.isPending.value && save.variables.value === 'publish'"
        @click="save.mutate('publish')"
      >
        Publicar agora
      </BaseButton>
    </div>
  </BaseDialog>
</template>
