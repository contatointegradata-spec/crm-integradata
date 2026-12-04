<script setup>
/**
 * Prévia do anúncio desenhada pelo próprio CRM (Feed do Facebook, Feed do Instagram,
 * Stories e Reels). Fica pronta na hora, sem chamar a Meta, e acompanha cada letra digitada.
 *
 * Por que não só a prévia oficial? Ela é uma página do facebook.com dentro de um iframe, e as
 * imagens vêm do CDN da Meta (fbcdn). Navegadores com proteção contra rastreamento (Edge, Brave,
 * Safari, Firefox estrito, bloqueadores) cortam esse CDN dentro de outro site, e a prévia aparece
 * sem foto. Aqui as imagens saem do próprio CRM, então sempre carregam.
 *
 * É uma aproximação fiel do layout, não uma cópia pixel a pixel: a oficial continua disponível
 * na revisão para conferir antes de publicar.
 */
import {
  Bookmark,
  ChevronRight,
  ChevronUp,
  Globe,
  Heart,
  MessageCircle,
  MoreHorizontal,
  Music2,
  Send,
  Share2,
  ThumbsUp,
  X,
} from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'

const props = defineProps({
  /** facebook_feed | instagram_feed | instagram_story | instagram_reels */
  placement: { type: String, required: true },
  pageName: { type: String, default: '' },
  igUsername: { type: String, default: '' },
  pageAvatar: { type: String, default: '' },
  igAvatar: { type: String, default: '' },
  text: { type: String, default: '' },
  headline: { type: String, default: '' },
  description: { type: String, default: '' },
  /** Linha pequena acima do título (domínio do site, "WhatsApp", "Formulário"...). */
  destination: { type: String, default: '' },
  /** Rótulo do botão; vazio = sem botão. */
  ctaLabel: { type: String, default: '' },
  /** [{ url, kind: 'image' | 'video', width, height }] */
  media: { type: Array, default: () => [] },
  /** Capa do vídeo (opcional). */
  cover: { type: String, default: '' },
  /** Curtir Página: o rodapé mostra a Página em vez do link. */
  pageLike: { type: Boolean, default: false },
  /** Versão vertical (9:16) para Stories e Reels; sem ela, usa a mídia do feed. */
  verticalMedia: { type: Object, default: null },
})

const isIg = computed(() => props.placement.startsWith('instagram'))
const isVertical = computed(
  () => props.placement === 'instagram_story' || props.placement === 'instagram_reels',
)
const name = computed(() =>
  isIg.value ? props.igUsername || props.pageName || 'sua_empresa' : props.pageName || 'Sua Página',
)
const avatarSrc = computed(() =>
  isIg.value ? props.igAvatar || props.pageAvatar : props.pageAvatar,
)
const initial = computed(() => (name.value.trim()[0] ?? '?').toUpperCase())

// Foto que falhou (ex.: sem foto na Meta) vira a inicial do nome.
const avatarFailed = ref(false)
watch(avatarSrc, () => (avatarFailed.value = false))
const broken = ref(new Set())
const markBroken = (url) => (broken.value = new Set([...broken.value, url]))

const carousel = computed(() => props.media.length > 1)
const first = computed(() => props.media[0] ?? null)
// O que mostrar: a mídia; se o vídeo não tocar no navegador (ex.: MOV do iPhone em HEVC), a capa.
const visual = computed(() => {
  const m = first.value
  const cover = props.cover && !broken.value.has(props.cover) ? props.cover : ''
  if (m && !broken.value.has(m.url)) return m
  if ((!m || m.kind === 'video') && cover) return { url: cover, kind: 'image' }
  return null
})

// Stories/Reels: a versão vertical, se houver. Sem ela, a Meta mostra a mídia do feed inteira,
// centralizada sobre um fundo (não corta). A prévia imita isso para não enganar.
const storyVisual = computed(() => {
  const v = props.verticalMedia
  if (v && !broken.value.has(v.url)) return v
  return visual.value
})
const storyFills = computed(() => {
  const m = storyVisual.value
  if (!m) return false
  if (m === props.verticalMedia) return true
  if (!m.width || !m.height) return false
  return m.width / m.height <= 0.6 // já é vertical (perto de 9:16)
})

// Proporção que a Meta usa no feed: entre 1,91:1 (deitada) e 4:5 (em pé). Stories/Reels: 9:16.
const feedRatio = computed(() => {
  const m = first.value
  if (carousel.value) return '1 / 1'
  if (!m?.width || !m?.height) return '1 / 1'
  const r = Math.min(1.91, Math.max(0.8, m.width / m.height))
  return `${r}`
})

// O Facebook corta o texto em ~3 linhas e o Instagram em ~2, com "Ver mais"/"mais".
const expanded = ref(false)
watch(
  () => props.text,
  () => (expanded.value = false),
)
const limit = computed(() => (isIg.value ? 90 : 160))
const longText = computed(() => props.text.length > limit.value)
const shownText = computed(() =>
  expanded.value || !longText.value ? props.text : `${props.text.slice(0, limit.value).trimEnd()}…`,
)
</script>

<template>
  <!-- Stories e Reels: tela vertical -->
  <div
    v-if="isVertical"
    class="relative mx-auto aspect-[9/16] w-full max-w-[270px] overflow-hidden rounded-xl bg-neutral-900 text-white"
    :aria-label="`Prévia: ${placement === 'instagram_reels' ? 'Reels' : 'Stories'} do Instagram`"
  >
    <template v-if="storyVisual">
      <!-- Sem versão vertical: fundo desfocado + mídia inteira no meio, como a Meta faz. -->
      <img
        v-if="!storyFills && storyVisual.kind !== 'video'"
        :src="storyVisual.url"
        alt=""
        aria-hidden="true"
        class="absolute inset-0 size-full scale-110 object-cover opacity-70 blur-xl"
      />
      <video
        v-if="storyVisual.kind === 'video'"
        :src="storyVisual.url"
        :poster="cover || undefined"
        class="absolute inset-0 size-full"
        :class="storyFills ? 'object-cover' : 'object-contain'"
        muted
        loop
        playsinline
        autoplay
        @error="markBroken(storyVisual.url)"
      />
      <img
        v-else
        :src="storyVisual.url"
        alt=""
        class="absolute inset-0 size-full"
        :class="storyFills ? 'object-cover' : 'object-contain'"
        @error="markBroken(storyVisual.url)"
      />
    </template>
    <div v-else class="absolute inset-0 grid place-items-center text-xs text-white/60">
      Sem mídia
    </div>
    <div class="absolute inset-x-0 top-0 bg-gradient-to-b from-black/50 to-transparent p-3">
      <div v-if="placement === 'instagram_story'" class="mb-2 h-0.5 rounded-full bg-white/40">
        <div class="h-full w-1/3 rounded-full bg-white" />
      </div>
      <div class="flex items-center gap-2 text-[12px]">
        <span
          class="grid size-7 shrink-0 place-items-center overflow-hidden rounded-full bg-white/20"
        >
          <img
            v-if="avatarSrc && !avatarFailed"
            :src="avatarSrc"
            alt=""
            class="size-full object-cover"
            @error="avatarFailed = true"
          />
          <span v-else class="font-medium">{{ initial }}</span>
        </span>
        <span class="min-w-0 truncate font-medium">{{ name }}</span>
        <span class="text-white/70">Patrocinado</span>
        <MoreHorizontal class="ml-auto size-4" aria-hidden="true" />
      </div>
    </div>
    <div
      v-if="placement === 'instagram_reels'"
      class="absolute bottom-24 right-2 flex flex-col items-center gap-4"
      aria-hidden="true"
    >
      <Heart class="size-6" />
      <MessageCircle class="size-6" />
      <Send class="size-6" />
      <MoreHorizontal class="size-6" />
    </div>
    <div
      class="absolute inset-x-0 bottom-0 space-y-2 bg-gradient-to-t from-black/70 to-transparent p-3 pt-10"
    >
      <p
        v-if="placement === 'instagram_reels' && text"
        class="line-clamp-2 pr-10 text-[12px] leading-snug"
      >
        <span class="font-medium">{{ name }}</span> {{ text }}
      </p>
      <p v-if="placement === 'instagram_reels'" class="flex items-center gap-1 text-[11px]">
        <Music2 class="size-3" aria-hidden="true" /> Áudio original
      </p>
      <div
        v-if="ctaLabel"
        class="flex flex-col items-center gap-0.5 text-[12px] font-medium"
        :class="placement === 'instagram_reels' ? 'rounded-md bg-white/20 py-2' : ''"
      >
        <ChevronUp v-if="placement === 'instagram_story'" class="size-4" aria-hidden="true" />
        <span
          :class="
            placement === 'instagram_story'
              ? 'rounded-full bg-white px-4 py-1.5 text-neutral-900'
              : ''
          "
          >{{ ctaLabel }}</span
        >
      </div>
    </div>
  </div>

  <!-- Feeds (Facebook e Instagram) -->
  <article
    v-else
    class="mx-auto w-full max-w-[360px] overflow-hidden rounded-lg border border-border bg-white text-[13px] text-neutral-900"
    :aria-label="`Prévia: ${isIg ? 'Feed do Instagram' : 'Feed do Facebook'}`"
  >
    <header class="flex items-center gap-2" :class="isIg ? 'px-3 py-2' : 'px-3 pb-2 pt-3'">
      <span
        class="grid shrink-0 place-items-center overflow-hidden rounded-full bg-neutral-200 text-neutral-600"
        :class="isIg ? 'size-8 ring-2 ring-pink-500/70 ring-offset-1' : 'size-10'"
      >
        <img
          v-if="avatarSrc && !avatarFailed"
          :src="avatarSrc"
          alt=""
          class="size-full object-cover"
          @error="avatarFailed = true"
        />
        <span v-else class="font-medium">{{ initial }}</span>
      </span>
      <div class="min-w-0 flex-1 leading-tight">
        <p class="truncate font-semibold">{{ name }}</p>
        <p class="flex items-center gap-1 text-[11px] text-neutral-500">
          Patrocinado
          <template v-if="!isIg">· <Globe class="size-3" aria-hidden="true" /></template>
        </p>
      </div>
      <MoreHorizontal class="size-5 text-neutral-600" aria-hidden="true" />
      <X v-if="!isIg" class="size-5 text-neutral-600" aria-hidden="true" />
    </header>

    <!-- Facebook: texto acima da mídia -->
    <p v-if="!isIg && text" class="whitespace-pre-line px-3 pb-2 leading-snug">
      {{ shownText }}
      <button
        v-if="longText && !expanded"
        type="button"
        class="font-medium text-neutral-500 hover:underline"
        @click="expanded = true"
      >
        Ver mais
      </button>
    </p>

    <!-- Mídia -->
    <div v-if="carousel" class="flex snap-x gap-2 overflow-x-auto px-3 pb-3">
      <figure
        v-for="(m, i) in media"
        :key="m.url + i"
        class="w-[78%] shrink-0 snap-start overflow-hidden rounded-md border border-neutral-200"
      >
        <div class="aspect-square bg-neutral-100">
          <img
            v-if="!broken.has(m.url)"
            :src="m.url"
            alt=""
            class="size-full object-cover"
            @error="markBroken(m.url)"
          />
        </div>
        <figcaption class="flex items-center gap-2 bg-neutral-50 px-2 py-2">
          <span class="line-clamp-2 min-w-0 flex-1 font-semibold leading-tight">
            {{ headline || pageName }}
          </span>
          <span
            v-if="ctaLabel"
            class="shrink-0 rounded bg-neutral-200 px-2 py-1 text-[11px] font-semibold"
          >
            {{ ctaLabel }}
          </span>
        </figcaption>
      </figure>
    </div>
    <div v-else class="bg-neutral-100" :style="{ aspectRatio: isIg ? '1 / 1' : feedRatio }">
      <template v-if="visual">
        <video
          v-if="visual.kind === 'video'"
          :src="visual.url"
          :poster="cover || undefined"
          class="size-full object-cover"
          muted
          loop
          playsinline
          autoplay
          @error="markBroken(visual.url)"
        />
        <img
          v-else
          :src="visual.url"
          alt=""
          class="size-full object-cover"
          @error="markBroken(visual.url)"
        />
      </template>
      <div v-else class="grid size-full place-items-center text-xs text-neutral-400">
        A imagem do anúncio aparece aqui
      </div>
    </div>

    <!-- Facebook: rodapé do link -->
    <div
      v-if="!isIg && !carousel && (ctaLabel || headline || destination)"
      class="flex items-center gap-3 bg-neutral-100 px-3 py-2.5"
    >
      <div class="min-w-0 flex-1 leading-tight">
        <p v-if="destination" class="truncate text-[11px] uppercase text-neutral-500">
          {{ destination }}
        </p>
        <p class="truncate font-semibold">{{ pageLike ? pageName : headline || pageName }}</p>
        <p v-if="description && !pageLike" class="truncate text-[12px] text-neutral-500">
          {{ description }}
        </p>
      </div>
      <span
        v-if="ctaLabel"
        class="flex shrink-0 items-center gap-1 rounded-md bg-neutral-200 px-3 py-1.5 text-[12px] font-semibold"
      >
        {{ ctaLabel }}
      </span>
    </div>

    <!-- Instagram: barra do botão logo abaixo da mídia -->
    <div
      v-if="isIg && ctaLabel"
      class="flex items-center justify-between border-b border-neutral-200 px-3 py-2.5 text-[13px] font-semibold text-sky-600"
    >
      {{ ctaLabel }}
      <ChevronRight class="size-4" aria-hidden="true" />
    </div>

    <!-- Ações -->
    <footer
      v-if="!isIg"
      class="flex justify-around border-t border-neutral-200 py-1.5 text-neutral-600"
    >
      <span class="flex items-center gap-1.5"
        ><ThumbsUp class="size-4" aria-hidden="true" /> Curtir</span
      >
      <span class="flex items-center gap-1.5"
        ><MessageCircle class="size-4" aria-hidden="true" /> Comentar</span
      >
      <span class="flex items-center gap-1.5"
        ><Share2 class="size-4" aria-hidden="true" /> Compartilhar</span
      >
    </footer>
    <template v-else>
      <div class="flex items-center gap-3 px-3 pb-1 pt-2.5" aria-hidden="true">
        <Heart class="size-5" />
        <MessageCircle class="size-5" />
        <Send class="size-5" />
        <Bookmark class="ml-auto size-5" />
      </div>
      <p v-if="text" class="whitespace-pre-line px-3 pb-3 leading-snug">
        <span class="font-semibold">{{ name }}</span> {{ shownText }}
        <button
          v-if="longText && !expanded"
          type="button"
          class="text-neutral-500"
          @click="expanded = true"
        >
          mais
        </button>
      </p>
    </template>
  </article>
</template>
