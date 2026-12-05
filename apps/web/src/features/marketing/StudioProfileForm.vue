<script setup>
/**
 * Perfil da marca do Estúdio (um por conta de marketing): o briefing que a IA segue e as cores
 * das artes. Abre num painel lateral; salvar fecha e avisa a página.
 */
import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { reactive, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import { useToast } from '@/composables/useToast'
import { marketingApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

import { parseLines, parseTimes } from './studio'

const props = defineProps({ profile: { type: Object, required: true } })
const emit = defineEmits(['saved'])
const toast = useToast()
const qc = useQueryClient()

// Campos de lista viram texto (uma linha por pilar; horários separados por vírgula).
const form = reactive({})
watch(
  () => props.profile,
  (p) =>
    Object.assign(form, {
      ...p,
      pillarsText: (p.pillars ?? []).join('\n'),
      timesText: (p.post_times ?? []).join(', '),
      facebook: (p.channels ?? []).includes('facebook'),
      instagram: (p.channels ?? []).includes('instagram'),
    }),
  { immediate: true },
)

const save = useMutation({
  mutationFn: () =>
    marketingApi.saveStudioProfile({
      brand_name: form.brand_name,
      handle: form.handle,
      about: form.about,
      audience: form.audience,
      offer: form.offer,
      pillars: parseLines(form.pillarsText),
      tone: form.tone,
      cta: form.cta,
      instructions: form.instructions,
      color_bg: form.color_bg,
      color_fg: form.color_fg,
      color_accent: form.color_accent,
      channels: [form.facebook && 'facebook', form.instagram && 'instagram'].filter(Boolean),
      post_times: parseTimes(form.timesText),
    }),
  onSuccess: (data) => {
    qc.setQueryData(['marketing', 'studio', 'profile'], data)
    toast.success('Perfil salvo')
    emit('saved')
  },
  onError: (err) => toast.error(errorMessage(err)),
})

const COLORS = [
  { key: 'color_bg', label: 'Fundo' },
  { key: 'color_fg', label: 'Texto' },
  { key: 'color_accent', label: 'Destaque' },
]
</script>

<template>
  <form class="space-y-5 p-6" @submit.prevent="save.mutate()">
    <div class="grid gap-4 sm:grid-cols-2">
      <BaseInput v-model="form.brand_name" label="Nome na arte" maxlength="120" />
      <BaseInput v-model="form.handle" label="@ no rodapé da arte" maxlength="60" />
    </div>
    <BaseTextarea
      v-model="form.about"
      label="Sobre (quem é, o que faz, diferenciais)"
      :rows="3"
      maxlength="3000"
    />
    <BaseTextarea v-model="form.audience" label="Para quem fala (público)" :rows="3" />
    <BaseTextarea v-model="form.offer" label="Oferta (o que quer vender agora)" :rows="2" />
    <BaseTextarea
      v-model="form.pillarsText"
      label="Pilares de conteúdo (um por linha; a IA reparte os posts entre eles)"
      :rows="5"
    />
    <div class="grid gap-4 sm:grid-cols-2">
      <BaseInput v-model="form.tone" label="Tom de voz" maxlength="300" />
      <BaseInput v-model="form.cta" label="Chamada para ação" maxlength="300" />
    </div>
    <BaseTextarea
      v-model="form.instructions"
      label="Regras extras para a IA (opcional)"
      :rows="2"
      placeholder="Ex.: não usar emojis; sempre citar Patos de Minas"
    />

    <fieldset>
      <legend class="mb-2 text-[13px] text-muted">Cores das artes</legend>
      <div class="flex flex-wrap gap-4">
        <label v-for="c in COLORS" :key="c.key" class="flex items-center gap-2 text-sm">
          <input
            v-model="form[c.key]"
            type="color"
            class="size-9 cursor-pointer rounded-md border border-border bg-bg p-0.5"
          />
          {{ c.label }}
          <span class="font-mono text-xs text-subtle">{{ form[c.key] }}</span>
        </label>
      </div>
    </fieldset>

    <div class="grid gap-4 sm:grid-cols-2">
      <fieldset>
        <legend class="mb-2 text-[13px] text-muted">Publicar em</legend>
        <div class="flex gap-4">
          <BaseCheckbox v-model="form.facebook" label="Facebook" />
          <BaseCheckbox v-model="form.instagram" label="Instagram" />
        </div>
      </fieldset>
      <BaseInput
        v-model="form.timesText"
        label="Horários de publicação"
        hint="Separados por vírgula. Ex.: 09:00, 12:30, 18:30"
      />
    </div>

    <div class="flex justify-end">
      <BaseButton type="submit" :loading="save.isPending.value">Salvar perfil</BaseButton>
    </div>
  </form>
</template>
