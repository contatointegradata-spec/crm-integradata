<script setup>
/**
 * Estúdio de conteúdo: gera posts em lote com IA (textos + artes no visual da marca), revisa,
 * e agenda vários de uma vez nos horários do perfil. Vale para a conta escolhida no topo
 * (Integradata ou cliente de tráfego). Quem publica no horário é o worker, como em Publicações.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { CalendarClock, Layers, Pencil, Settings2, Sparkles, Trash2 } from 'lucide-vue-next'
import { computed, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import SlideOver from '@/components/ui/SlideOver.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useMarketingAccounts } from '@/composables/useMarketingAccounts'
import { useToast } from '@/composables/useToast'
import StudioPostEditor from '@/features/marketing/StudioPostEditor.vue'
import StudioProfileForm from '@/features/marketing/StudioProfileForm.vue'
import { COUNTS, FORMATS, WEEKDAYS, parseTimes } from '@/features/marketing/studio'
import { marketingApi } from '@/lib/crm'
import { errorMessage, formatDateTime } from '@/lib/format'

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()
const { current, connectRoute } = useMarketingAccounts()

const conn = useQuery({ queryKey: ['marketing', 'connection'], queryFn: marketingApi.connection })
const connected = computed(() => !!conn.data.value?.connected && !!conn.data.value?.page_id)
const profile = useQuery({
  queryKey: ['marketing', 'studio', 'profile'],
  queryFn: marketingApi.studioProfile,
  enabled: connected,
})
const tab = ref('draft')
const posts = useQuery({
  queryKey: computed(() => ['marketing', 'studio', 'posts', tab.value]),
  queryFn: () => marketingApi.studioPosts(tab.value),
  enabled: connected,
})
const invalidate = () => qc.invalidateQueries({ queryKey: ['marketing', 'studio', 'posts'] })

// --- Perfil -----------------------------------------------------------------------------
const profileOpen = ref(false)

// --- Gerar ------------------------------------------------------------------------------
const gen = reactive({ count: 6, format: 'mix', pillar: '', theme: '' })
const pillarOptions = computed(() => [
  { value: '', label: 'Todos os pilares' },
  ...(profile.data.value?.pillars ?? []).map((p) => ({ value: p, label: p })),
])
const generate = useMutation({
  mutationFn: () =>
    marketingApi.studioGenerate({
      count: Number(gen.count),
      format: gen.format,
      pillar: gen.pillar || null,
      theme: gen.theme || null,
    }),
  onSuccess: (data) => {
    toast.success(`${data.length} posts criados como rascunho`)
    tab.value = 'draft'
    invalidate()
  },
  onError: (err) => toast.error(errorMessage(err)),
})

// --- Seleção e agendamento --------------------------------------------------------------
const selected = ref(new Set())
watch([tab, () => posts.data.value], () => (selected.value = new Set()))
const drafts = computed(() => posts.data.value ?? [])
const allSelected = computed(
  () => drafts.value.length > 0 && selected.value.size === drafts.value.length,
)
function toggle(id, on) {
  const next = new Set(selected.value)
  on ? next.add(id) : next.delete(id)
  selected.value = next
}
function toggleAll(on) {
  selected.value = new Set(on ? drafts.value.map((p) => p.id) : [])
}

const tomorrow = () => {
  const d = new Date()
  d.setDate(d.getDate() + 1)
  return d.toLocaleDateString('sv-SE') // AAAA-MM-DD no fuso do navegador
}
const plan = reactive({ start: tomorrow(), times: '', weekdays: [0, 1, 2, 3, 4, 5] })
watch(
  () => profile.data.value,
  (p) => {
    if (p && !plan.times) plan.times = (p.post_times ?? []).join(', ')
  },
  { immediate: true },
)
function toggleDay(day) {
  plan.weekdays = plan.weekdays.includes(day)
    ? plan.weekdays.filter((d) => d !== day)
    : [...plan.weekdays, day].sort()
}
const schedule = useMutation({
  mutationFn: () =>
    marketingApi.studioSchedule({
      post_ids: [...selected.value],
      start_date: plan.start || null,
      times: parseTimes(plan.times),
      weekdays: plan.weekdays,
    }),
  onSuccess: (data) => {
    const dates = data.map((p) => p.scheduled_at).sort()
    toast.success(
      `${data.length} agendados: de ${formatDateTime(dates[0])} a ${formatDateTime(dates.at(-1))}`,
    )
    qc.invalidateQueries({ queryKey: ['marketing', 'posts'] })
    invalidate()
  },
  onError: (err) => toast.error(errorMessage(err)),
})

// --- Editar / excluir -------------------------------------------------------------------
const editing = ref(null)
function onEdited() {
  editing.value = null
  invalidate()
}
const remove = useMutation({
  mutationFn: (id) => marketingApi.studioRemove(id),
  onSuccess: invalidate,
  onError: (err) => toast.error(errorMessage(err)),
})
async function askRemove(post) {
  const ok = await confirm({
    title: 'Excluir este post?',
    message: 'O texto e as artes serão apagados.',
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate(post.id)
}

const TABS = [
  { value: 'draft', label: 'Rascunhos' },
  { value: 'scheduled', label: 'Agendados' },
  { value: 'published', label: 'Publicados' },
]
const CHANNEL = { facebook: 'Facebook', instagram: 'Instagram' }
</script>

<template>
  <div class="page">
    <header class="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 class="page-title">Estúdio de conteúdo</h1>
        <p class="mt-1 text-sm text-muted">
          A IA escreve uma leva de posts com a voz de {{ current.name }}, o CRM desenha as artes e
          você agenda tudo de uma vez.
        </p>
      </div>
      <BaseButton v-if="profile.data.value" variant="secondary" @click="profileOpen = true">
        <Settings2 class="size-4" aria-hidden="true" />
        Perfil da marca
      </BaseButton>
    </header>

    <div v-if="conn.isPending.value" class="space-y-3">
      <SkeletonBlock v-for="i in 3" :key="i" class="h-24" />
    </div>
    <div v-else-if="!connected" class="card">
      <EmptyState
        :icon="Sparkles"
        title="Conecte a Página do Facebook"
        description="O Estúdio publica na Página e no Instagram ligados à conta escolhida no topo."
      >
        <RouterLink
          :to="connectRoute"
          class="inline-flex h-9 items-center rounded-md bg-brand px-4 text-sm text-white hover:bg-brand-hover"
        >
          Configurar
        </RouterLink>
      </EmptyState>
    </div>

    <template v-else-if="profile.data.value">
      <div
        v-if="!profile.data.value.ai_configured"
        class="mb-4 rounded-lg border border-warning/40 bg-warning/5 p-3 text-sm"
        role="status"
      >
        A IA não está configurada no servidor (falta a <code>ANTHROPIC_API_KEY</code> no .env).
      </div>

      <section v-if="!profile.data.value.saved" class="card mb-6 p-5">
        <h2 class="text-[15px] font-normal">Primeiro passo: o perfil da marca</h2>
        <p class="mt-1 text-sm text-muted">
          Diga quem é {{ current.name }}, para quem fala, o que vende e os temas fixos. A IA segue
          esse briefing em todo post. Já deixamos uma sugestão para você revisar.
        </p>
        <BaseButton class="mt-4" @click="profileOpen = true">Revisar e salvar perfil</BaseButton>
      </section>

      <section v-else class="card mb-6 p-5" aria-labelledby="gen-title">
        <h2 id="gen-title" class="mb-4 text-[15px] font-normal">Gerar nova leva</h2>
        <form class="grid gap-4 md:grid-cols-4" @submit.prevent="generate.mutate()">
          <BaseSelect v-model="gen.count" label="Quantidade" :options="COUNTS" />
          <BaseSelect v-model="gen.format" label="Formato" :options="FORMATS" />
          <BaseSelect v-model="gen.pillar" label="Pilar" :options="pillarOptions" />
          <BaseInput
            v-model="gen.theme"
            label="Tema da leva (opcional)"
            placeholder="Ex.: Black Friday, volta às aulas"
            maxlength="500"
          />
          <div class="flex items-center gap-3 md:col-span-4">
            <BaseButton
              type="submit"
              :loading="generate.isPending.value"
              :disabled="!profile.data.value.ai_configured"
            >
              <Sparkles class="size-4" aria-hidden="true" />
              Gerar posts
            </BaseButton>
            <span v-if="generate.isPending.value" class="text-sm text-muted" role="status">
              Escrevendo e desenhando as artes… pode levar até 1 minuto.
            </span>
          </div>
        </form>
      </section>

      <div class="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div class="flex gap-1" role="group" aria-label="Situação">
          <button
            v-for="t in TABS"
            :key="t.value"
            type="button"
            class="rounded-md px-3 py-1.5 text-sm transition-colors duration-fast"
            :class="t.value === tab ? 'bg-surface-muted text-fg' : 'text-muted hover:text-fg'"
            :aria-pressed="t.value === tab"
            @click="tab = t.value"
          >
            {{ t.label }}
          </button>
        </div>
        <BaseCheckbox
          v-if="tab === 'draft' && drafts.length"
          :model-value="allSelected"
          :indeterminate="selected.size > 0 && !allSelected"
          label="Selecionar todos"
          @update:model-value="toggleAll"
        />
      </div>

      <p v-if="posts.isPending.value" class="text-sm text-muted">Carregando…</p>
      <div v-else-if="!drafts.length" class="card">
        <EmptyState
          :icon="Layers"
          :title="tab === 'draft' ? 'Nenhum rascunho' : 'Nada por aqui'"
          :description="
            tab === 'draft'
              ? 'Gere uma leva acima. Os posts chegam aqui para você revisar antes de agendar.'
              : 'Os posts do Estúdio aparecem aqui conforme forem agendados e publicados.'
          "
        />
      </div>
      <ul v-else class="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <li
          v-for="post in drafts"
          :key="post.id"
          class="card flex flex-col overflow-hidden"
          :class="selected.has(post.id) ? 'ring-2 ring-brand/40' : ''"
        >
          <div class="relative">
            <img
              v-if="post.media[0]"
              :src="post.media[0].url"
              :alt="post.studio?.slides?.[0]?.title?.replaceAll('*', '') || 'Arte do post'"
              class="aspect-[4/5] w-full bg-surface-muted object-cover"
              loading="lazy"
            />
            <span
              v-if="post.media.length > 1"
              class="absolute right-2 top-2 rounded bg-black/60 px-2 py-0.5 text-xs text-white"
            >
              1/{{ post.media.length }}
            </span>
            <label
              v-if="tab === 'draft'"
              class="absolute left-2 top-2 rounded bg-white/90 p-1.5 shadow-sm"
            >
              <input
                type="checkbox"
                class="size-4 accent-[rgb(var(--color-brand))]"
                :checked="selected.has(post.id)"
                :aria-label="`Selecionar post ${post.studio?.pillar ?? ''}`"
                @change="toggle(post.id, $event.target.checked)"
              />
            </label>
          </div>
          <div class="flex flex-1 flex-col gap-2 p-4">
            <p class="text-xs text-muted">
              {{ post.studio?.pillar }} ·
              {{ post.studio?.format === 'carousel' ? 'Carrossel' : 'Arte única' }} ·
              {{ post.channels.map((c) => CHANNEL[c]).join(' + ') }}
            </p>
            <p class="line-clamp-4 whitespace-pre-line text-sm font-light">{{ post.caption }}</p>
            <p v-if="post.scheduled_at" class="text-xs text-muted">
              <CalendarClock class="mr-1 inline size-3.5" aria-hidden="true" />
              {{ formatDateTime(post.published_at || post.scheduled_at) }}
            </p>
            <div class="mt-auto flex gap-2 pt-2">
              <BaseButton
                v-if="['draft', 'scheduled', 'error'].includes(post.status)"
                variant="secondary"
                size="sm"
                @click="editing = post"
              >
                <Pencil class="size-4" aria-hidden="true" />
                Editar
              </BaseButton>
              <BaseButton
                v-if="post.status !== 'published'"
                variant="ghost"
                size="sm"
                :aria-label="'Excluir post'"
                @click="askRemove(post)"
              >
                <Trash2 class="size-4" aria-hidden="true" />
              </BaseButton>
            </div>
          </div>
        </li>
      </ul>

      <!-- Barra de agendamento: aparece com rascunhos selecionados -->
      <section
        v-if="tab === 'draft' && selected.size"
        class="sticky bottom-4 mt-6 rounded-lg border border-border bg-bg p-4 shadow-lg"
        aria-label="Agendar selecionados"
      >
        <form class="flex flex-wrap items-end gap-4" @submit.prevent="schedule.mutate()">
          <BaseInput v-model="plan.start" type="date" label="A partir de" class="w-40" />
          <BaseInput
            v-model="plan.times"
            label="Horários"
            placeholder="09:00, 18:30"
            class="w-48"
          />
          <fieldset>
            <legend class="mb-1.5 text-[13px] text-muted">Dias</legend>
            <div class="flex gap-1">
              <button
                v-for="d in WEEKDAYS"
                :key="d.value"
                type="button"
                class="h-10 w-11 rounded-md border text-sm transition-colors duration-fast"
                :class="
                  plan.weekdays.includes(d.value)
                    ? 'border-brand bg-brand/10 text-fg'
                    : 'border-border text-muted'
                "
                :aria-pressed="plan.weekdays.includes(d.value)"
                @click="toggleDay(d.value)"
              >
                {{ d.label }}
              </button>
            </div>
          </fieldset>
          <BaseButton type="submit" :loading="schedule.isPending.value" class="ml-auto">
            <CalendarClock class="size-4" aria-hidden="true" />
            Agendar {{ selected.size }} {{ selected.size === 1 ? 'post' : 'posts' }}
          </BaseButton>
        </form>
        <p class="mt-2 text-xs text-muted">
          Um post por horário, pulando os horários já ocupados. Dá para mudar cada um depois em
          Publicações.
        </p>
      </section>
    </template>

    <SlideOver
      :open="profileOpen"
      :title="`Perfil da marca · ${current.name}`"
      @close="profileOpen = false"
    >
      <StudioProfileForm
        v-if="profile.data.value"
        :profile="profile.data.value"
        @saved="profileOpen = false"
      />
    </SlideOver>
    <SlideOver :open="!!editing" title="Editar post" @close="editing = null">
      <StudioPostEditor v-if="editing" :post="editing" @saved="onEdited" />
    </SlideOver>
  </div>
</template>
