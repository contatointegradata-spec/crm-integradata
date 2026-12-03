<script setup>
/**
 * Escolher imagens (e, nos anúncios, vídeos) para publicações e anúncios. Cada arquivo sobe
 * na hora para o CRM (imagem vira JPEG; vídeo MP4/MOV vai como está).
 * O v-model é a lista de mídias [{ id, kind, url, width, height, ... }].
 */
import { ArrowLeft, ArrowRight, ImagePlus, TriangleAlert, X } from 'lucide-vue-next'
import { computed, ref } from 'vue'

import { useToast } from '@/composables/useToast'
import { marketingApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const model = defineModel({ type: Array, default: () => [] })
const props = defineProps({
  max: { type: Number, default: 10 },
  /** Mostra aviso quando a proporção não serve para o Instagram. */
  instagram: { type: Boolean, default: false },
  label: { type: String, default: 'Imagens' },
  /** Aceita vídeo (MP4/MOV), só para anúncios. */
  video: { type: Boolean, default: false },
})
const accept = computed(() =>
  ['image/jpeg,image/png,image/webp', props.video && 'video/mp4,video/quicktime']
    .filter(Boolean)
    .join(','),
)

const toast = useToast()
const input = ref(null)
const uploading = ref(0)

async function onFiles(event) {
  const files = [...(event.target.files ?? [])].slice(0, props.max - model.value.length)
  event.target.value = ''
  for (const file of files) {
    uploading.value++
    try {
      const media = await marketingApi.upload(file)
      model.value = [...model.value, media]
    } catch (err) {
      toast.error(`${file.name}: ${errorMessage(err)}`)
    } finally {
      uploading.value--
    }
  }
}
function remove(i) {
  model.value = model.value.filter((_, idx) => idx !== i)
}
function move(i, delta) {
  const list = [...model.value]
  const [item] = list.splice(i, 1)
  list.splice(i + delta, 0, item)
  model.value = list
}
</script>

<template>
  <div>
    <span class="mb-1.5 block text-[13px] text-muted">{{ label }}</span>
    <ul class="flex flex-wrap gap-3">
      <li
        v-for="(m, i) in model"
        :key="m.id"
        class="group relative size-28 overflow-hidden rounded-md border border-border bg-surface"
      >
        <video
          v-if="m.kind === 'video'"
          :src="m.url"
          class="size-full object-cover"
          muted
          preload="metadata"
          :aria-label="m.filename"
        />
        <img v-else :src="m.url" :alt="m.filename" class="size-full object-cover" />
        <span
          v-if="instagram && !m.instagram_ok"
          class="absolute inset-x-0 bottom-0 flex items-center gap-1 bg-warning-soft px-1.5 py-0.5 text-[11px] text-warning-fg"
          title="O Instagram aceita de 4:5 (retrato) a 1,91:1 (paisagem)"
        >
          <TriangleAlert class="size-3" aria-hidden="true" /> Proporção
        </span>
        <div
          class="absolute right-1 top-1 flex gap-0.5 opacity-0 transition-opacity duration-fast focus-within:opacity-100 group-hover:opacity-100"
        >
          <button
            v-if="i > 0"
            type="button"
            class="rounded bg-bg/90 p-1 text-fg"
            :aria-label="`Mover imagem ${i + 1} para a esquerda`"
            @click="move(i, -1)"
          >
            <ArrowLeft class="size-3.5" aria-hidden="true" />
          </button>
          <button
            v-if="i < model.length - 1"
            type="button"
            class="rounded bg-bg/90 p-1 text-fg"
            :aria-label="`Mover imagem ${i + 1} para a direita`"
            @click="move(i, 1)"
          >
            <ArrowRight class="size-3.5" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="rounded bg-bg/90 p-1 text-fg"
            :aria-label="`Remover imagem ${i + 1}`"
            @click="remove(i)"
          >
            <X class="size-3.5" aria-hidden="true" />
          </button>
        </div>
      </li>
      <li v-if="model.length < max">
        <button
          type="button"
          class="flex size-28 flex-col items-center justify-center gap-1 rounded-md border border-dashed border-border-strong text-xs text-muted transition-colors duration-fast hover:bg-surface-muted hover:text-fg"
          :disabled="uploading > 0"
          @click="input?.click()"
        >
          <ImagePlus class="size-5" aria-hidden="true" />
          {{ uploading ? 'Enviando…' : 'Adicionar' }}
        </button>
        <input
          ref="input"
          type="file"
          :accept="accept"
          class="sr-only"
          :multiple="max > 1"
          tabindex="-1"
          aria-hidden="true"
          @change="onFiles"
        />
      </li>
    </ul>
  </div>
</template>
