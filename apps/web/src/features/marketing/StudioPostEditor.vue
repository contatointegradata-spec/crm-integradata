<script setup>
/**
 * Edita um post do Estúdio: textos de cada arte (o CRM redesenha ao salvar), legenda e canais.
 * Palavras entre *asteriscos* no título saem na cor de destaque.
 */
import { useMutation } from '@tanstack/vue-query'
import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-vue-next'
import { reactive, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import { useToast } from '@/composables/useToast'
import { marketingApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const MAX_SLIDES = 8
const props = defineProps({ post: { type: Object, required: true } })
const emit = defineEmits(['saved'])
const toast = useToast()

const form = reactive({ slides: [], caption: '', facebook: true, instagram: true })
watch(
  () => props.post,
  (p) =>
    Object.assign(form, {
      slides: (p.studio?.slides ?? []).map((s) => ({ ...s })),
      caption: p.caption,
      facebook: p.channels.includes('facebook'),
      instagram: p.channels.includes('instagram'),
    }),
  { immediate: true },
)

function move(i, delta) {
  const j = i + delta
  if (j < 0 || j >= form.slides.length) return
  const [item] = form.slides.splice(i, 1)
  form.slides.splice(j, 0, item)
}

const save = useMutation({
  mutationFn: () =>
    marketingApi.studioUpdate(props.post.id, {
      caption: form.caption,
      slides: form.slides,
      channels: [form.facebook && 'facebook', form.instagram && 'instagram'].filter(Boolean),
    }),
  onSuccess: (data) => {
    toast.success('Post atualizado')
    emit('saved', data)
  },
  onError: (err) => toast.error(errorMessage(err)),
})
</script>

<template>
  <form class="space-y-5 p-6" @submit.prevent="save.mutate()">
    <div class="flex gap-2 overflow-x-auto pb-1">
      <img
        v-for="(m, i) in post.media"
        :key="m.id"
        :src="m.url"
        :alt="`Arte ${i + 1}`"
        class="h-40 w-32 shrink-0 rounded-md border border-border object-cover"
      />
    </div>

    <ol class="space-y-4">
      <li v-for="(slide, i) in form.slides" :key="i" class="rounded-lg border border-border p-3">
        <div class="mb-2 flex items-center justify-between">
          <span class="text-[13px] text-muted">
            {{ form.slides.length > 1 ? `Slide ${i + 1}` : 'Arte' }}
          </span>
          <div class="flex gap-1">
            <button
              type="button"
              class="rounded p-1 text-muted hover:bg-surface-muted disabled:opacity-40"
              :disabled="i === 0"
              aria-label="Subir slide"
              @click="move(i, -1)"
            >
              <ArrowUp class="size-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="rounded p-1 text-muted hover:bg-surface-muted disabled:opacity-40"
              :disabled="i === form.slides.length - 1"
              aria-label="Descer slide"
              @click="move(i, 1)"
            >
              <ArrowDown class="size-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="rounded p-1 text-muted hover:bg-surface-muted disabled:opacity-40"
              :disabled="form.slides.length === 1"
              aria-label="Remover slide"
              @click="form.slides.splice(i, 1)"
            >
              <Trash2 class="size-4" aria-hidden="true" />
            </button>
          </div>
        </div>
        <div class="space-y-3">
          <BaseInput
            v-model="slide.title"
            label="Título"
            maxlength="200"
            hint="Use *asteriscos* para a cor de destaque."
          />
          <BaseTextarea v-model="slide.body" label="Texto de apoio" :rows="3" maxlength="600" />
        </div>
      </li>
    </ol>
    <BaseButton
      v-if="form.slides.length < MAX_SLIDES"
      variant="secondary"
      size="sm"
      @click="form.slides.push({ title: '', body: '' })"
    >
      <Plus class="size-4" aria-hidden="true" />
      Adicionar slide
    </BaseButton>

    <BaseTextarea v-model="form.caption" label="Legenda" :rows="8" maxlength="2200" />
    <div class="flex gap-4">
      <BaseCheckbox v-model="form.facebook" label="Facebook" />
      <BaseCheckbox v-model="form.instagram" label="Instagram" />
    </div>

    <div class="flex justify-end">
      <BaseButton type="submit" :loading="save.isPending.value">Salvar e redesenhar</BaseButton>
    </div>
  </form>
</template>
