<script setup>
/**
 * Assistente "Nova campanha", na mesma ordem do Gerenciador de Anúncios da Meta:
 * 1. Objetivo (Reconhecimento, Tráfego, Engajamento, Leads, Promoção do app, Vendas)
 * 2. Local da conversão (site, WhatsApp, Messenger, Direct, ligações, formulário...) + meta de
 *    desempenho (o que a Meta otimiza)
 * 3. Público (cidades, idade, gênero, interesses, públicos de remarketing)
 * 4. Posicionamentos e orçamento
 * 5. Anúncio (imagem, carrossel, vídeo ou publicação existente)
 * 6. Revisão
 *
 * A prévia do anúncio (AdPreview) é desenhada pelo CRM e atualiza enquanto a pessoa digita.
 * A prévia oficial da Meta continua na revisão, como conferência opcional.
 *
 * O catálogo vem do back-end (GET /marketing/goals), então a tela nunca oferece algo que a API
 * não sabe criar. Tudo nasce PAUSADO: nada é cobrado até clicar em "Ativar".
 */
import { useMutation, useQuery } from '@tanstack/vue-query'
import {
  Filter,
  MapPin,
  Megaphone,
  MessagesSquare,
  MousePointerClick,
  ShoppingBag,
  Smartphone,
  X,
} from 'lucide-vue-next'
import { computed, reactive, ref, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import MoneyInput from '@/components/ui/MoneyInput.vue'
import SlideOver from '@/components/ui/SlideOver.vue'
import { useToast } from '@/composables/useToast'
import AdPreviewPanel from '@/features/marketing/AdPreviewPanel.vue'
import ImagePicker from '@/features/marketing/ImagePicker.vue'
import { marketingApi } from '@/lib/crm'
import { errorMessage, formatBRL } from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const props = defineProps({
  open: { type: Boolean, default: false },
  /** Objetivo já escolhido ao abrir (ex.: atalho "Remarketing" na tela de Públicos). */
  initialGoal: { type: String, default: '' },
  /** Públicos já incluídos ao abrir (IDs da Meta). */
  initialAudiences: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'created'])
const toast = useToast()

const OBJECTIVE_ICONS = {
  awareness: Megaphone,
  traffic: MousePointerClick,
  engagement: MessagesSquare,
  leads: Filter,
  app: Smartphone,
  sales: ShoppingBag,
}
const STEPS = ['Objetivo', 'Conversão', 'Público', 'Orçamento', 'Anúncio', 'Revisão']
const NEED_LABEL = {
  page: 'Página',
  ig: 'Instagram ligado',
  link: 'link',
  form: 'formulário',
  pixel: 'pixel',
  phone: 'telefone',
  app: 'app',
  video: 'vídeo',
  post: 'publicação',
}

const catalog = useQuery({
  queryKey: ['marketing', 'goals'],
  queryFn: marketingApi.goals,
  staleTime: Infinity,
  enabled: () => props.open,
})
const connection = useQuery({
  queryKey: ['marketing', 'connection'],
  queryFn: marketingApi.connection,
  enabled: () => props.open,
})
// Forma de pagamento: sem ela a Meta recusa a campanha no fim. Avisamos logo no começo.
const billing = useQuery({
  queryKey: ['marketing', 'billing'],
  queryFn: marketingApi.billing,
  enabled: () => props.open,
  staleTime: 60_000,
})
const objectives = computed(() => catalog.data.value?.objectives ?? [])
const goalsOf = (group) => (catalog.data.value?.goals ?? []).filter((g) => g.group === group)
const goal = computed(() => (catalog.data.value?.goals ?? []).find((g) => g.key === form.goal))
const needs = computed(() => new Set(goal.value?.needs ?? []))
const fixedPlatforms = computed(() => goal.value?.platforms ?? null)
const isBoost = computed(() => form.goal === 'post_engagement')
const placementLabel = (k) =>
  (catalog.data.value?.placements ?? []).find((p) => p.key === k)?.label ?? k
const linkCtas = computed(() =>
  (catalog.data.value?.ctas ?? []).map((c) => ({ value: c.key, label: c.label })),
)
// Anúncios de conversa (WhatsApp, Messenger, Direct): dá para trocar o texto do botão.
const messageCtas = computed(() =>
  (goal.value?.cta_choices ?? []).map((k) => ({
    value: k,
    label: catalog.data.value?.cta_labels?.[k] ?? k,
  })),
)
const pixelEvents = computed(() =>
  (catalog.data.value?.pixel_events ?? []).map((e) => ({ value: e.key, label: e.label })),
)
const optimizationOptions = computed(() =>
  (goal.value?.optimizations ?? []).map((o) => ({ value: o.key, label: o.label })),
)

const step = ref(0)
const form = reactive({})
function reset() {
  step.value = 0
  previews.value = []
  Object.assign(form, {
    name: '',
    objective: 'engagement',
    goal: props.initialGoal || 'whatsapp',
    optimization: null,
    pixel_event: null,
    phone: '',
    app_id: '',
    app_store_url: '',
    cities: [],
    age_min: 18,
    age_max: 65,
    genders: 'all',
    advantage_audience: true,
    interests: [],
    custom_audiences: [...props.initialAudiences],
    excluded_audiences: [],
    placement_mode: 'auto',
    placements: {
      facebook: true,
      instagram: true,
      messenger: false,
      audience_network: false,
      threads: false,
    },
    budget_type: 'daily',
    daily_budget: '20.00',
    lifetime_budget: '300.00',
    cost_cap: '',
    start: '',
    end: '',
    format: 'single',
    media: [],
    cover: [],
    // Versão vertical (9:16) para Stories; opcional.
    vertical: [],
    message_cta: null,
    primary_text: '',
    headline: '',
    description: '',
    link: '',
    cta: 'LEARN_MORE',
    lead_form_id: null,
    post_id: null,
  })
  if (props.initialAudiences.length) form.advantage_audience = false
  const g = catalog.data.value?.goals.find((x) => x.key === form.goal)
  if (g) form.objective = g.group
}
watch(
  () => props.open,
  (o) => o && reset(),
  { immediate: true },
)
// O objetivo inicial define o grupo quando o catálogo chega.
watch(
  () => catalog.data.value,
  (data) => {
    const g = data?.goals.find((x) => x.key === form.goal)
    if (g) form.objective = g.group
  },
)
function chooseObjective(key) {
  form.objective = key
  const first = goalsOf(key)[0]
  if (first && goal.value?.group !== key) chooseGoal(first.key)
}
function chooseGoal(key) {
  form.goal = key
  form.optimization = null
  form.pixel_event = null
  if (isBoost.value) form.format = 'post'
  else if (form.format === 'post') form.format = 'single'
  if (needs.value.has('video')) form.format = 'video'
}

// --- Cidades e interesses (busca na Meta, com espera para não chamar a cada tecla) ---
function debounced(fn, ms = 350) {
  let t = null
  return (...args) => {
    clearTimeout(t)
    t = setTimeout(() => fn(...args), ms)
  }
}
const cityQuery = ref('')
const cityResults = ref([])
watch(
  cityQuery,
  debounced(async (q) => {
    if (q.trim().length < 2) return (cityResults.value = [])
    try {
      cityResults.value = await marketingApi.geo(q.trim())
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }),
)
function addCity(c) {
  if (!form.cities.some((x) => x.key === c.key)) {
    form.cities.push({ key: c.key, name: `${c.name} - ${c.region ?? ''}`, radius_km: 15 })
  }
  cityQuery.value = ''
  cityResults.value = []
}
const interestQuery = ref('')
const interestResults = ref([])
watch(
  interestQuery,
  debounced(async (q) => {
    if (q.trim().length < 2) return (interestResults.value = [])
    try {
      interestResults.value = await marketingApi.interests(q.trim())
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }),
)
function addInterest(i) {
  if (!form.interests.some((x) => x.id === i.id)) form.interests.push({ id: i.id, name: i.name })
  interestQuery.value = ''
  interestResults.value = []
}
const sizeLabel = (i) =>
  i.size_lower
    ? `${(i.size_lower / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mi+`
    : ''

// --- Dados auxiliares ---
const audiences = useQuery({
  queryKey: ['marketing', 'audiences'],
  queryFn: marketingApi.audiences,
  enabled: () => props.open,
})
const audienceOptions = computed(() =>
  (audiences.data.value ?? []).map((a) => ({ value: a.external_id, label: a.name })),
)
const audienceName = (id) =>
  (audiences.data.value ?? []).find((a) => a.external_id === id)?.name ?? id
function toggleAudience(list, id) {
  const i = form[list].indexOf(id)
  if (i >= 0) form[list].splice(i, 1)
  else if (id) form[list].push(id)
}
const leadForms = useQuery({
  queryKey: ['marketing', 'lead-forms'],
  queryFn: marketingApi.leadForms,
  enabled: () => props.open && needs.value.has('form'),
})
const leadFormOptions = computed(() =>
  (leadForms.data.value ?? []).map((f) => ({ value: f.id, label: f.name })),
)
const posts = useQuery({
  queryKey: ['marketing', 'posts', { status: 'published' }],
  queryFn: () => marketingApi.posts({ status: 'published' }),
  enabled: () => props.open && isBoost.value,
})
const postOptions = computed(() =>
  (posts.data.value ?? [])
    .filter((p) => p.permalinks?.facebook)
    .map((p) => ({
      value: p.id,
      label: `${new Date(p.published_at ?? p.created_at).toLocaleDateString('pt-BR')} · ${
        p.caption.slice(0, 70) || '(sem texto)'
      }`,
    })),
)
const pixelReady = computed(() => !!connection.data.value?.pixel_id)
const igReady = computed(() => !!connection.data.value?.ig_user_id)

const days = computed(() => {
  if (!form.start || !form.end) return null
  const d = (new Date(form.end) - new Date(form.start)) / 86400000
  return d > 0 ? Math.ceil(d) : null
})
// Horas entre o início (ou agora) e o fim. A Meta exige pelo menos 24 h com orçamento diário.
const scheduleHours = computed(() => {
  if (!form.end) return null
  const start = form.start ? new Date(form.start) : new Date()
  return (new Date(form.end) - start) / 3600000
})
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`
// Facebook e Instagram não têm negrito: "**texto**" aparece com os asteriscos no anúncio.
const hasMarkdown = computed(() => /\*\*[^*]+\*\*|__[^_]+__/.test(form.primary_text))
function stripMarkdown() {
  form.primary_text = form.primary_text
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/__([^_]+)__/g, '$1')
}

const chosenPlacements = computed(() =>
  Object.entries(form.placements)
    .filter(([, on]) => on)
    .map(([k]) => k),
)

function body() {
  const toIso = (v) => (v ? new Date(v).toISOString() : null)
  const isVideo = form.format === 'video'
  const usesLinkCta = needs.value.has('link') && goal.value?.cta !== null
  return {
    name: form.name,
    goal: form.goal,
    optimization: form.optimization || null,
    pixel_event: needs.value.has('pixel') ? form.pixel_event || null : null,
    budget_type: form.budget_type,
    daily_budget: form.budget_type === 'daily' ? form.daily_budget : null,
    lifetime_budget: form.budget_type === 'lifetime' ? form.lifetime_budget : null,
    cost_cap: form.cost_cap && Number(form.cost_cap) > 0 ? form.cost_cap : null,
    cities: form.cities,
    age_min: Number(form.age_min),
    age_max: Number(form.age_max),
    genders: form.genders === 'all' ? [] : [Number(form.genders)],
    interests: form.interests,
    custom_audiences: form.custom_audiences,
    excluded_audiences: form.excluded_audiences,
    advantage_audience: form.advantage_audience,
    placement_mode: fixedPlatforms.value ? 'manual' : form.placement_mode,
    platforms:
      fixedPlatforms.value ??
      (chosenPlacements.value.length ? chosenPlacements.value : ['facebook']),
    start_time: toIso(form.start),
    end_time: toIso(form.end),
    media_id: form.format === 'single' || isVideo ? (form.media[0]?.id ?? null) : null,
    media_ids: form.format === 'carousel' ? form.media.map((m) => m.id) : [],
    cover_id: isVideo ? (form.cover[0]?.id ?? null) : null,
    vertical_media_id:
      form.format !== 'carousel' && !isBoost.value ? (form.vertical[0]?.id ?? null) : null,
    post_id: isBoost.value ? form.post_id : null,
    primary_text: isBoost.value ? '' : form.primary_text,
    headline: form.headline || null,
    description: form.description || null,
    link: needs.value.has('link') ? form.link || null : null,
    cta: usesLinkCta ? form.cta : messageCtas.value.length ? form.message_cta || null : null,
    lead_form_id: needs.value.has('form') ? form.lead_form_id : null,
    phone: needs.value.has('phone') ? form.phone : null,
    app_id: needs.value.has('app') ? form.app_id : null,
    app_store_url: needs.value.has('app') ? form.app_store_url : null,
  }
}

const stepError = computed(() => {
  const s = step.value
  if (s === 0 && form.name.trim().length < 3) return 'Dê um nome à campanha.'
  if (s === 1) {
    if (!goal.value) return 'Escolha onde a conversão acontece.'
    if (needs.value.has('pixel') && !pixelReady.value)
      return 'Este objetivo precisa do pixel: configure em Marketing › Pixel e conversões.'
    if (needs.value.has('ig') && !igReady.value)
      return 'Ligue o Instagram à Página em Configurações › Integrações.'
    if (needs.value.has('phone') && form.phone.replace(/\D/g, '').length < 10)
      return 'Informe o telefone com DDD.'
    if (needs.value.has('app') && (!/^\d{5,}$/.test(form.app_id) || !form.app_store_url))
      return 'Informe o ID do app e o link da loja.'
  }
  if (s === 2 && Number(form.age_min) > Number(form.age_max)) return 'Idade inválida.'
  if (s === 3) {
    if (!fixedPlatforms.value && form.placement_mode === 'manual') {
      if (!chosenPlacements.value.length) return 'Escolha pelo menos um posicionamento.'
      if (form.placements.messenger && !form.placements.facebook)
        return 'Messenger só funciona junto com o Facebook.'
      if (form.placements.threads && !form.placements.instagram)
        return 'Threads só funciona junto com o Instagram.'
    }
    if (form.budget_type === 'daily' && !(Number(form.daily_budget) >= 6))
      return 'Mínimo de R$ 6,00 por dia.'
    if (form.end && new Date(form.end) <= new Date()) return 'O fim precisa ser no futuro.'
    if (scheduleHours.value !== null && scheduleHours.value <= 0)
      return 'O fim precisa ser depois do início.'
    if (form.budget_type === 'daily' && scheduleHours.value !== null && scheduleHours.value < 24)
      return 'Com orçamento diário, a Meta exige pelo menos 24 horas no ar. Aumente o fim ou deixe em branco.'
    if (form.budget_type === 'lifetime') {
      if (!days.value) return 'Orçamento total precisa de início e fim.'
      if (Number(form.lifetime_budget) < 6 * days.value)
        return `Mínimo de ${formatBRL(6 * days.value)} para ${days.value} dias.`
    }
  }
  if (s === 4) {
    if (isBoost.value) return form.post_id ? '' : 'Escolha a publicação.'
    if (form.format === 'carousel' && form.media.length < 2)
      return 'O carrossel precisa de 2 a 10 imagens.'
    if (form.format === 'video' && form.media[0]?.kind !== 'video')
      return 'Envie o vídeo do anúncio.'
    if (form.format === 'single' && !form.media.length) return 'Escolha a imagem do anúncio.'
    if (form.format === 'single' && form.media[0]?.kind === 'video')
      return 'Para vídeo, escolha o formato “Vídeo”.'
    if (!form.primary_text.trim()) return 'Escreva o texto do anúncio.'
    if (needs.value.has('link') && !form.link) return 'Informe o link de destino.'
    if (needs.value.has('form') && !form.lead_form_id) return 'Escolha o formulário.'
    const opt = form.optimization || goal.value?.optimizations[0]?.key
    if (['THRUPLAY', 'TWO_SECOND_CONTINUOUS_VIDEO_VIEWS'].includes(opt) && form.format !== 'video')
      return 'A meta escolhida (visualização de vídeo) precisa de um vídeo.'
  }
  return ''
})

// Prévia oficial da Meta: o back-end devolve só o endereço do iframe do facebook.com.
const previews = ref([])
const previewedBody = ref('')
const preview = useMutation({
  mutationFn: () => {
    previewedBody.value = JSON.stringify(body())
    return marketingApi.preview(body())
  },
  onSuccess: (data) => (previews.value = data),
  onError: (err) => toast.error(errorMessage(err)),
})
// Mudou algo depois de gerar? A oficial fica desatualizada (a do CRM acompanha sozinha).
const previewsStale = computed(
  () => previews.value.length > 0 && previewedBody.value !== JSON.stringify(body()),
)
const create = useMutation({
  mutationFn: () => marketingApi.createCampaign(body()),
  onSuccess: (campaign) => {
    toast.success('Campanha criada pausada na Meta. Confira e clique em Ativar.')
    // A Meta pode recusar a versão vertical ou o botão trocado: o CRM cria o padrão e avisa.
    for (const w of campaign.warnings ?? []) toast.info(w, { duration: 12000 })
    emit('created', campaign)
  },
  onError: (err) => {
    toast.error(errorMessage(err))
    if (err?.code === 'billing_required') billing.refetch()
  },
})

const objectiveLabel = computed(
  () => objectives.value.find((o) => o.key === form.objective)?.label ?? '',
)
const optimizationLabel = computed(
  () =>
    goal.value?.optimizations.find(
      (o) => o.key === (form.optimization || goal.value.optimizations[0].key),
    )?.label ?? '',
)
// --- Prévia desenhada pelo CRM ---
const ui = useUiStore()
const DESTINATIONS = {
  WHATSAPP: 'WhatsApp',
  MESSENGER: 'Messenger',
  INSTAGRAM_DIRECT: 'Instagram Direct',
  INSTAGRAM_PROFILE: 'Instagram',
  PHONE_CALL: 'Ligação',
  ON_PAGE: 'Facebook',
}
function hostOf(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return ''
  }
}
const selectedPost = computed(() => (posts.data.value ?? []).find((p) => p.id === form.post_id))
const adPreview = computed(() => {
  const conn = connection.data.value ?? {}
  const g = goal.value
  // Mesmo botão que o back-end monta (campaigns.call_to_action): fixo pelo objetivo, escolhido
  // pela pessoa nos objetivos com link, ou "Saiba mais".
  const usesLinkCta = needs.value.has('link') && g?.cta !== null
  const ctaKey = isBoost.value
    ? null
    : (messageCtas.value.length && form.message_cta) ||
      (g?.fixed_cta ?? (usesLinkCta ? form.cta : g?.cta) ?? 'LEARN_MORE')
  const media = isBoost.value
    ? (selectedPost.value?.media ?? [])
    : form.format === 'video'
      ? form.media.slice(0, 1)
      : form.media
  let destination = DESTINATIONS[g?.destination_type] ?? ''
  if (form.goal === 'leads') destination = 'Formulário'
  else if (needs.value.has('app')) destination = hostOf(form.app_store_url)
  else if (!destination) destination = hostOf(form.link)
  return {
    pageName: conn.page_name ?? '',
    igUsername: conn.ig_username ?? '',
    pageAvatar: conn.page_id ? marketingApi.avatarUrl('page', ui.marketingAccountId) : '',
    igAvatar: conn.ig_user_id ? marketingApi.avatarUrl('instagram', ui.marketingAccountId) : '',
    text: isBoost.value ? (selectedPost.value?.caption ?? '') : form.primary_text,
    headline: isBoost.value ? '' : form.headline,
    description: isBoost.value ? '' : form.description,
    destination,
    ctaLabel: ctaKey ? (catalog.data.value?.cta_labels?.[ctaKey] ?? '') : '',
    media: media.map((m) => ({ url: m.url, kind: m.kind, width: m.width, height: m.height })),
    cover: form.format === 'video' ? (form.cover[0]?.url ?? '') : '',
    verticalMedia:
      !isBoost.value && form.format !== 'carousel' && form.vertical[0]
        ? {
            url: form.vertical[0].url,
            kind: form.vertical[0].kind,
            width: form.vertical[0].width,
            height: form.vertical[0].height,
          }
        : null,
    pageLike: g?.fixed_cta === 'LIKE_PAGE',
  }
})
const previewPlacements = computed(() => {
  const plats =
    fixedPlatforms.value ??
    (form.placement_mode === 'auto' ? ['facebook', 'instagram'] : chosenPlacements.value)
  const out = []
  if (plats.includes('facebook')) out.push({ key: 'facebook_feed', label: 'Feed do Facebook' })
  if (plats.includes('instagram')) {
    out.push({ key: 'instagram_feed', label: 'Feed do Instagram' })
    out.push({ key: 'instagram_story', label: 'Stories' })
    if (form.format === 'video') out.push({ key: 'instagram_reels', label: 'Reels' })
  }
  if (!out.length) out.push({ key: 'facebook_feed', label: 'Feed do Facebook' })
  return out
})

const placementSummary = computed(() =>
  fixedPlatforms.value
    ? fixedPlatforms.value.map(placementLabel).join(', ')
    : form.placement_mode === 'auto'
      ? 'Advantage+ (automático)'
      : chosenPlacements.value.map(placementLabel).join(', '),
)
</script>

<template>
  <SlideOver
    :open="open"
    title="Nova campanha"
    :width="step >= 4 ? 'max-w-5xl' : 'max-w-3xl'"
    @close="emit('close')"
  >
    <div class="flex min-h-full flex-col">
      <div class="flex-1 p-5">
        <div
          v-if="billing.data.value && !billing.data.value.ok"
          role="alert"
          class="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-warning-fg/30 bg-warning-fg/5 px-4 py-3 text-sm"
        >
          <p class="min-w-0 flex-1">{{ billing.data.value.message }}</p>
          <a
            v-if="billing.data.value.billing_url"
            :href="billing.data.value.billing_url"
            target="_blank"
            rel="noopener noreferrer"
            class="font-medium underline underline-offset-2"
            >Abrir Central de Cobranças</a
          >
          <button
            type="button"
            class="text-muted underline underline-offset-2 hover:text-fg"
            :disabled="billing.isFetching.value"
            @click="billing.refetch()"
          >
            {{ billing.isFetching.value ? 'Verificando…' : 'Já cadastrei, verificar' }}
          </button>
        </div>
        <ol class="mb-6 flex flex-wrap gap-2 text-xs" aria-label="Etapas">
          <li
            v-for="(s, i) in STEPS"
            :key="s"
            class="rounded-full px-3 py-1"
            :class="
              i === step
                ? 'bg-brand text-white'
                : i < step
                  ? 'bg-brand-soft text-brand-fg'
                  : 'bg-surface-muted text-muted'
            "
            :aria-current="i === step ? 'step' : undefined"
          >
            {{ i + 1 }}. {{ s }}
          </li>
        </ol>

        <p v-if="catalog.isLoading.value" class="text-sm text-muted">Carregando objetivos…</p>

        <!-- 1. Objetivo -->
        <section v-else-if="step === 0" class="space-y-4">
          <BaseInput
            v-model="form.name"
            label="Nome da campanha"
            placeholder="Ex.: Engajamento | Página nova | Dez"
            maxlength="200"
          />
          <fieldset>
            <legend class="mb-2 flex w-full justify-between text-[13px] text-muted">
              Escolha um objetivo da campanha
              <RouterLink
                to="/documentacao?secao=como-criar-campanhas"
                target="_blank"
                class="underline-offset-2 hover:text-fg hover:underline"
                >Guia: qual objetivo usar?</RouterLink
              >
            </legend>
            <div class="grid gap-3 sm:grid-cols-2">
              <label
                v-for="o in objectives"
                :key="o.key"
                class="flex cursor-pointer gap-3 rounded-lg border p-3 transition-colors duration-fast"
                :class="
                  form.objective === o.key
                    ? 'border-brand bg-brand-soft'
                    : 'border-border hover:border-border-strong'
                "
              >
                <input
                  type="radio"
                  :checked="form.objective === o.key"
                  class="sr-only"
                  @change="chooseObjective(o.key)"
                />
                <component
                  :is="OBJECTIVE_ICONS[o.key]"
                  class="mt-0.5 size-5 shrink-0"
                  aria-hidden="true"
                />
                <span>
                  <span class="block text-sm font-medium">{{ o.label }}</span>
                  <span class="block text-xs text-muted">{{ o.hint }}</span>
                </span>
              </label>
            </div>
          </fieldset>
        </section>

        <!-- 2. Local da conversão e meta de desempenho -->
        <section v-else-if="step === 1" class="space-y-5">
          <fieldset>
            <legend class="mb-2 text-[13px] text-muted">
              {{ objectiveLabel }}: onde a conversão acontece?
            </legend>
            <div class="grid gap-2 sm:grid-cols-2">
              <label
                v-for="g in goalsOf(form.objective)"
                :key="g.key"
                class="cursor-pointer rounded-lg border px-3 py-2.5 transition-colors duration-fast"
                :class="
                  form.goal === g.key
                    ? 'border-brand bg-brand-soft'
                    : 'border-border hover:border-border-strong'
                "
              >
                <input
                  type="radio"
                  :checked="form.goal === g.key"
                  class="sr-only"
                  @change="chooseGoal(g.key)"
                />
                <span class="block text-sm font-medium">{{ g.label }}</span>
                <span v-if="g.hint" class="block text-xs text-muted">{{ g.hint }}</span>
                <span
                  v-if="g.needs.some((n) => !['page', 'link'].includes(n))"
                  class="mt-1 block text-[11px] text-subtle"
                >
                  Precisa de:
                  {{
                    g.needs
                      .filter((n) => !['page', 'link'].includes(n))
                      .map((n) => NEED_LABEL[n])
                      .join(', ')
                  }}
                </span>
              </label>
            </div>
          </fieldset>

          <template v-if="goal">
            <BaseSelect
              v-if="optimizationOptions.length > 1"
              v-model="form.optimization"
              label="Meta de desempenho"
              :options="optimizationOptions"
              :placeholder="`Padrão: ${goal.optimizations[0].label}`"
            />
            <p v-else class="text-sm text-muted">
              Meta de desempenho: <span class="text-fg">{{ goal.optimizations[0].label }}</span>
            </p>

            <div v-if="needs.has('pixel')" class="space-y-2">
              <p
                v-if="!pixelReady"
                class="rounded-md bg-warning-soft px-3 py-2 text-sm text-warning-fg"
              >
                Escolha ou crie o pixel em
                <RouterLink to="/marketing/pixel" class="underline"
                  >Marketing › Pixel e conversões</RouterLink
                >.
              </p>
              <BaseSelect
                v-model="form.pixel_event"
                label="Evento de conversão do pixel"
                :options="pixelEvents"
                :placeholder="`Padrão: ${pixelEvents.find((e) => e.value === goal.pixel_event)?.label ?? 'Lead'}`"
              />
            </div>
            <BaseInput
              v-if="needs.has('phone')"
              v-model="form.phone"
              label="Telefone para o botão “Ligar agora”"
              placeholder="(34) 99999-0000"
            />
            <div v-if="needs.has('app')" class="grid gap-4 sm:grid-cols-2">
              <BaseInput v-model="form.app_id" label="ID do app na Meta" placeholder="123456789" />
              <BaseInput
                v-model="form.app_store_url"
                label="Link da loja"
                type="url"
                placeholder="https://play.google.com/store/apps/details?id=..."
              />
            </div>
            <p v-if="needs.has('ig') && !igReady" class="text-sm text-warning-fg">
              Ligue o Instagram à Página em Configurações › Integrações.
            </p>
          </template>
        </section>

        <!-- 3. Público -->
        <section v-else-if="step === 2" class="space-y-5">
          <div>
            <BaseInput
              v-model="cityQuery"
              label="Cidades"
              placeholder="Digite e escolha (ex.: Patos de Minas). Vazio = Brasil inteiro"
              autocomplete="off"
            />
            <ul
              v-if="cityResults.length"
              class="mt-1 max-h-48 overflow-auto rounded-md border border-border bg-bg shadow-popover"
            >
              <li v-for="c in cityResults" :key="c.key">
                <button
                  type="button"
                  class="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-surface-muted"
                  @click="addCity(c)"
                >
                  <MapPin class="size-4 text-muted" aria-hidden="true" />
                  {{ c.name }} <span class="text-muted">· {{ c.region }}</span>
                </button>
              </li>
            </ul>
            <ul v-if="form.cities.length" class="mt-3 space-y-2">
              <li
                v-for="(c, i) in form.cities"
                :key="c.key"
                class="flex items-center gap-3 rounded-md border border-border px-3 py-2 text-sm"
              >
                <span class="flex-1">{{ c.name }}</span>
                <label class="flex items-center gap-2 text-xs text-muted">
                  Raio
                  <input
                    v-model.number="c.radius_km"
                    type="number"
                    min="1"
                    max="80"
                    class="w-16 rounded border border-border px-2 py-1 text-sm text-fg"
                  />
                  km
                </label>
                <button
                  type="button"
                  class="rounded p-1 text-muted hover:bg-surface-muted"
                  :aria-label="`Remover ${c.name}`"
                  @click="form.cities.splice(i, 1)"
                >
                  <X class="size-4" aria-hidden="true" />
                </button>
              </li>
            </ul>
          </div>
          <div class="grid gap-4 sm:grid-cols-3">
            <BaseInput
              v-model="form.age_min"
              label="Idade mínima"
              type="number"
              min="18"
              max="65"
            />
            <BaseInput
              v-model="form.age_max"
              label="Idade máxima"
              type="number"
              min="18"
              max="65"
            />
            <BaseSelect
              v-model="form.genders"
              label="Gênero"
              :options="[
                { value: 'all', label: 'Todos' },
                { value: '1', label: 'Homens' },
                { value: '2', label: 'Mulheres' },
              ]"
            />
          </div>

          <div>
            <BaseInput
              v-model="interestQuery"
              label="Interesses (público detalhado, opcional)"
              placeholder="Ex.: empreendedorismo, marketing digital, odontologia"
              autocomplete="off"
            />
            <ul
              v-if="interestResults.length"
              class="mt-1 max-h-56 overflow-auto rounded-md border border-border bg-bg shadow-popover"
            >
              <li v-for="i in interestResults" :key="i.id">
                <button
                  type="button"
                  class="flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-sm hover:bg-surface-muted"
                  @click="addInterest(i)"
                >
                  <span>
                    {{ i.name }}
                    <span v-if="i.path" class="block text-xs text-muted">{{ i.path }}</span>
                  </span>
                  <span class="text-xs text-muted">{{ sizeLabel(i) }}</span>
                </button>
              </li>
            </ul>
            <div v-if="form.interests.length" class="mt-2 flex flex-wrap gap-2">
              <span
                v-for="(i, idx) in form.interests"
                :key="i.id"
                class="inline-flex items-center gap-1 rounded-full bg-surface-muted px-2.5 py-1 text-xs"
              >
                {{ i.name }}
                <button
                  type="button"
                  :aria-label="`Remover ${i.name}`"
                  class="rounded p-0.5 hover:bg-bg"
                  @click="form.interests.splice(idx, 1)"
                >
                  <X class="size-3" aria-hidden="true" />
                </button>
              </span>
            </div>
          </div>

          <div class="grid gap-4 sm:grid-cols-2">
            <div>
              <BaseSelect
                :model-value="null"
                label="Incluir públicos (remarketing)"
                :options="audienceOptions"
                placeholder="Adicionar público…"
                @update:model-value="(v) => toggleAudience('custom_audiences', v)"
              />
              <div class="mt-2 flex flex-wrap gap-2">
                <span
                  v-for="id in form.custom_audiences"
                  :key="id"
                  class="inline-flex items-center gap-1 rounded-full bg-brand-soft px-2.5 py-1 text-xs text-brand-fg"
                >
                  {{ audienceName(id) }}
                  <button
                    type="button"
                    class="rounded p-0.5"
                    :aria-label="`Remover ${audienceName(id)}`"
                    @click="toggleAudience('custom_audiences', id)"
                  >
                    <X class="size-3" aria-hidden="true" />
                  </button>
                </span>
              </div>
            </div>
            <div>
              <BaseSelect
                :model-value="null"
                label="Excluir públicos"
                :options="audienceOptions"
                placeholder="Excluir público…"
                @update:model-value="(v) => toggleAudience('excluded_audiences', v)"
              />
              <div class="mt-2 flex flex-wrap gap-2">
                <span
                  v-for="id in form.excluded_audiences"
                  :key="id"
                  class="inline-flex items-center gap-1 rounded-full bg-surface-muted px-2.5 py-1 text-xs"
                >
                  {{ audienceName(id) }}
                  <button
                    type="button"
                    class="rounded p-0.5"
                    :aria-label="`Remover ${audienceName(id)}`"
                    @click="toggleAudience('excluded_audiences', id)"
                  >
                    <X class="size-3" aria-hidden="true" />
                  </button>
                </span>
              </div>
            </div>
          </div>
          <p v-if="!audienceOptions.length" class="text-xs text-muted">
            Crie públicos (quem interagiu, visitantes do site, clientes do CRM) em
            <RouterLink to="/marketing/publicos" class="underline">Marketing › Públicos</RouterLink
            >.
          </p>

          <div class="rounded-md border border-border p-3">
            <BaseCheckbox
              v-model="form.advantage_audience"
              label="Público Advantage+ (a Meta pode ampliar o público para achar mais resultado)"
            />
            <p class="mt-1 pl-6 text-xs text-muted">
              Ligado: idade, interesses e públicos viram sugestões. Desligado: o anúncio só aparece
              exatamente para quem você escolheu (use em remarketing).
            </p>
          </div>
        </section>

        <!-- 4. Posicionamentos e orçamento -->
        <section v-else-if="step === 3" class="space-y-5">
          <p v-if="fixedPlatforms" class="text-sm text-muted">
            Este objetivo roda em: {{ fixedPlatforms.map(placementLabel).join(', ') }}.
          </p>
          <fieldset v-else class="space-y-2">
            <legend class="mb-1 text-[13px] text-muted">Posicionamentos</legend>
            <label class="flex items-start gap-2 text-sm">
              <input v-model="form.placement_mode" type="radio" value="auto" class="mt-1" />
              <span>
                Advantage+ (recomendado)
                <span class="block text-xs text-muted">
                  A Meta distribui entre Facebook, Instagram, Messenger, Threads e Audience Network
                  onde o resultado sai mais barato.
                </span>
              </span>
            </label>
            <label class="flex items-start gap-2 text-sm">
              <input v-model="form.placement_mode" type="radio" value="manual" class="mt-1" />
              Manual
            </label>
            <div
              v-if="form.placement_mode === 'manual'"
              class="flex flex-wrap gap-x-6 gap-y-2 pl-6"
            >
              <BaseCheckbox
                v-for="p in catalog.data.value?.placements ?? []"
                :key="p.key"
                v-model="form.placements[p.key]"
                :label="p.label"
              />
            </div>
          </fieldset>

          <fieldset class="space-y-3">
            <legend class="mb-1 text-[13px] text-muted">Orçamento</legend>
            <div class="flex gap-6 text-sm">
              <label class="flex items-center gap-2">
                <input v-model="form.budget_type" type="radio" value="daily" /> Diário
              </label>
              <label class="flex items-center gap-2">
                <input v-model="form.budget_type" type="radio" value="lifetime" /> Total do período
              </label>
            </div>
            <MoneyInput
              v-if="form.budget_type === 'daily'"
              v-model="form.daily_budget"
              label="Quanto investir por dia"
            />
            <MoneyInput
              v-else
              v-model="form.lifetime_budget"
              label="Quanto investir no período todo"
            />
            <div class="grid gap-4 sm:grid-cols-2">
              <BaseInput
                v-model="form.start"
                :label="form.budget_type === 'lifetime' ? 'Início' : 'Início (opcional)'"
                type="datetime-local"
              />
              <BaseInput
                v-model="form.end"
                :label="form.budget_type === 'lifetime' ? 'Fim' : 'Fim (opcional)'"
                type="datetime-local"
              />
            </div>
            <p class="text-sm text-muted">
              <template v-if="form.budget_type === 'daily'">
                ≈ {{ formatBRL(Number(form.daily_budget || 0) * 30) }} por mês se ficar ativa o mês
                inteiro.
                <template v-if="days">
                  Neste período ({{ plural(days, 'dia', 'dias') }}): até
                  {{ formatBRL(Number(form.daily_budget || 0) * days) }}.</template
                >
              </template>
              <template v-else-if="days">
                ≈ {{ formatBRL(Number(form.lifetime_budget || 0) / days) }} por dia em
                {{ plural(days, 'dia', 'dias') }}.
              </template>
            </p>
            <MoneyInput v-model="form.cost_cap" label="Limite de custo por resultado (opcional)" />
            <p class="-mt-2 text-xs text-muted">
              Vazio = menor custo (recomendado no começo). Com limite, a Meta tenta não passar desse
              custo médio, mas pode entregar menos.
            </p>
          </fieldset>
        </section>

        <!-- 5. Anúncio -->
        <section v-else-if="step === 4" class="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div v-if="isBoost" class="space-y-4">
            <BaseSelect
              v-model="form.post_id"
              label="Publicação da Página"
              :options="postOptions"
              placeholder="Escolha"
            />
            <p class="text-xs text-muted">
              Aparecem as publicações feitas pelo CRM no Facebook (Marketing › Publicações). O
              anúncio usa o post como está, com as curtidas e comentários que ele já tem.
            </p>
          </div>
          <div v-else class="space-y-4">
            <fieldset>
              <legend class="mb-2 text-[13px] text-muted">Formato</legend>
              <div class="flex flex-wrap gap-4 text-sm">
                <label v-if="!needs.has('video')" class="flex items-center gap-2">
                  <input
                    v-model="form.format"
                    type="radio"
                    value="single"
                    @change="((form.media = []), (form.vertical = []))"
                  />
                  Imagem única
                </label>
                <label v-if="!needs.has('video')" class="flex items-center gap-2">
                  <input
                    v-model="form.format"
                    type="radio"
                    value="carousel"
                    @change="((form.media = []), (form.vertical = []))"
                  />
                  Carrossel
                </label>
                <label class="flex items-center gap-2">
                  <input
                    v-model="form.format"
                    type="radio"
                    value="video"
                    @change="((form.media = []), (form.vertical = []))"
                  />
                  Vídeo
                </label>
              </div>
            </fieldset>
            <ImagePicker
              v-if="form.format === 'single'"
              v-model="form.media"
              :max="1"
              label="Imagem (1080×1080 funciona em todos os posicionamentos)"
            />
            <ImagePicker
              v-else-if="form.format === 'carousel'"
              v-model="form.media"
              :max="10"
              label="Imagens do carrossel (2 a 10, na ordem dos cartões)"
            />
            <div v-else class="grid gap-4 sm:grid-cols-2">
              <ImagePicker
                v-model="form.media"
                :max="1"
                video
                label="Vídeo (MP4/MOV, até 100 MB)"
              />
              <ImagePicker v-model="form.cover" :max="1" label="Capa (opcional)" />
            </div>
            <p v-if="form.format === 'video'" class="-mt-2 text-xs text-muted">
              Sem capa, a Meta usa um quadro do vídeo.
            </p>
            <div v-if="form.format !== 'carousel'" class="space-y-1.5">
              <ImagePicker
                v-model="form.vertical"
                :max="1"
                :video="form.format === 'video'"
                :label="
                  form.format === 'video'
                    ? 'Vídeo vertical para Stories (9:16, opcional)'
                    : 'Imagem vertical para Stories (1080×1920, opcional)'
                "
              />
              <p class="text-xs text-muted">
                Sem ela, os Stories mostram a mídia do feed inteira no meio da tela, com fundo.
                Deixe o texto e o botão longe das bordas de cima e de baixo (14% de cada lado).
              </p>
            </div>
            <BaseTextarea
              v-model="form.primary_text"
              label="Texto principal"
              :rows="4"
              maxlength="2000"
              placeholder="Ex.: Seu site profissional em 7 dias, com formulário que manda o cliente direto para o seu WhatsApp."
            />
            <p v-if="hasMarkdown" class="-mt-2 text-xs text-warning-fg">
              Facebook e Instagram não têm negrito: os asteriscos (**) vão aparecer no anúncio.
              <button type="button" class="underline underline-offset-2" @click="stripMarkdown">
                Remover asteriscos
              </button>
            </p>
            <div class="grid gap-4 sm:grid-cols-2">
              <BaseInput v-model="form.headline" label="Título (opcional)" maxlength="255" />
              <BaseInput v-model="form.description" label="Descrição (opcional)" maxlength="255" />
            </div>
            <BaseSelect
              v-if="messageCtas.length"
              v-model="form.message_cta"
              label="Botão"
              placeholder="Enviar mensagem (padrão)"
              :options="messageCtas.slice(1)"
            />
            <template v-if="needs.has('link')">
              <div class="grid gap-4 sm:grid-cols-[2fr_1fr]">
                <BaseInput
                  v-model="form.link"
                  label="Link de destino"
                  type="url"
                  placeholder="https://seusite.com.br/?utm_source=facebook&utm_id={{campaign.id}}"
                />
                <BaseSelect
                  v-if="goal?.cta !== null"
                  v-model="form.cta"
                  label="Botão"
                  :options="linkCtas"
                />
              </div>
              <p class="text-xs text-muted">
                Dica: inclua <code v-pre>utm_id={{ campaign.id }}</code> no link para o CRM ligar
                cada lead do site a esta campanha.
              </p>
            </template>
            <div v-if="needs.has('form')">
              <BaseSelect
                v-model="form.lead_form_id"
                label="Formulário de cadastro (criado na Página)"
                :options="leadFormOptions"
                placeholder="Escolha"
              />
              <p class="mt-1.5 text-xs text-muted">
                Os formulários são criados no Meta Business Suite. Os leads chegam ao CRM pelo
                webhook do Lead Ads.
              </p>
            </div>
          </div>
          <aside aria-label="Prévia do anúncio" class="space-y-2 lg:sticky lg:top-0 lg:self-start">
            <p class="text-[13px] text-muted">Prévia</p>
            <AdPreviewPanel :placements="previewPlacements" :ad="adPreview" />
          </aside>
        </section>

        <!-- 6. Revisão -->
        <section v-else class="space-y-4">
          <dl class="grid gap-3 rounded-lg border border-border p-4 text-sm sm:grid-cols-2">
            <div>
              <dt class="text-xs text-muted">Campanha</dt>
              <dd>{{ form.name }}</dd>
            </div>
            <div>
              <dt class="text-xs text-muted">Objetivo · conversão</dt>
              <dd>{{ objectiveLabel }} · {{ goal?.label }}</dd>
            </div>
            <div>
              <dt class="text-xs text-muted">Meta de desempenho</dt>
              <dd>{{ optimizationLabel }}</dd>
            </div>
            <div>
              <dt class="text-xs text-muted">Posicionamentos</dt>
              <dd>{{ placementSummary }}</dd>
            </div>
            <div>
              <dt class="text-xs text-muted">Público</dt>
              <dd>
                {{ form.cities.length ? form.cities.map((c) => c.name).join(', ') : 'Brasil' }} ·
                {{ form.age_min }}–{{ form.age_max }} anos
                <template v-if="form.interests.length">
                  · {{ form.interests.length }} interesse(s)</template
                >
                <template v-if="form.custom_audiences.length">
                  · {{ form.custom_audiences.length }} público(s)</template
                >
                · {{ form.advantage_audience ? 'Advantage+' : 'exato' }}
              </dd>
            </div>
            <div>
              <dt class="text-xs text-muted">Orçamento</dt>
              <dd>
                <template v-if="form.budget_type === 'daily'">
                  {{ formatBRL(form.daily_budget) }} por dia
                </template>
                <template v-else>{{ formatBRL(form.lifetime_budget) }} no período</template>
                <template v-if="form.cost_cap"> · limite {{ formatBRL(form.cost_cap) }}</template>
              </dd>
            </div>
          </dl>
          <div class="grid gap-6 lg:grid-cols-[340px_minmax(0,1fr)]">
            <div class="space-y-2">
              <p class="text-[13px] text-muted">Prévia do anúncio</p>
              <AdPreviewPanel :placements="previewPlacements" :ad="adPreview" />
            </div>
            <div class="space-y-3">
              <div>
                <p class="text-[13px] text-muted">Prévia oficial da Meta (opcional)</p>
                <p class="mt-1 text-xs text-muted">
                  A Meta monta o anúncio com o criativo real. Leva alguns segundos e as imagens vêm
                  do Facebook: se o navegador bloquear conteúdo do Facebook em outros sites, use
                  “Abrir no Facebook”.
                </p>
              </div>
              <BaseButton
                variant="secondary"
                :loading="preview.isPending.value"
                @click="preview.mutate()"
              >
                {{ previews.length ? 'Gerar de novo' : 'Ver prévia oficial da Meta' }}
              </BaseButton>
              <p v-if="previewsStale" class="text-xs text-warning-fg">
                Você mudou o anúncio depois de gerar: a prévia oficial abaixo é da versão anterior.
              </p>
              <figure v-for="p in previews" :key="p.format" class="space-y-1">
                <figcaption class="flex items-center justify-between text-xs text-muted">
                  {{ p.label }}
                  <a
                    v-if="p.url"
                    :href="p.url"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="underline-offset-2 hover:text-fg hover:underline"
                    >Abrir no Facebook</a
                  >
                </figcaption>
                <p v-if="p.error" class="text-sm text-danger-fg">{{ p.error }}</p>
                <iframe
                  v-else-if="p.url"
                  :src="p.url"
                  :title="`Prévia oficial: ${p.label}`"
                  class="h-[560px] w-full rounded-md border border-border bg-white"
                  sandbox="allow-scripts allow-same-origin allow-popups"
                  loading="lazy"
                />
              </figure>
            </div>
          </div>
          <p class="rounded-md bg-surface px-3 py-2 text-sm text-muted">
            A campanha será criada <strong class="font-medium text-fg">pausada</strong>: nada é
            cobrado até você clicar em “Ativar”. A Meta ainda revisa o anúncio antes de veicular.
          </p>
        </section>

        <p v-if="stepError" class="mt-4 text-sm text-danger-fg" role="alert">{{ stepError }}</p>
      </div>
      <footer
        class="sticky bottom-0 flex justify-between gap-2 border-t border-border bg-bg px-5 py-3"
      >
        <BaseButton variant="ghost" :disabled="step === 0" @click="step--">Voltar</BaseButton>
        <BaseButton v-if="step < STEPS.length - 1" :disabled="!!stepError" @click="step++">
          Continuar
        </BaseButton>
        <BaseButton v-else :loading="create.isPending.value" @click="create.mutate()">
          Criar campanha pausada
        </BaseButton>
      </footer>
    </div>
  </SlideOver>
</template>
