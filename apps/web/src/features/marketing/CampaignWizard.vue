<script setup>
/**
 * Assistente "Nova campanha": perguntas simples que o back-end traduz para a Meta
 * (campanha → conjunto → criativo → anúncio). Tudo é criado PAUSADO: depois de conferir no
 * CRM (ou no Gerenciador), é só clicar em "Ativar".
 */
import { useMutation, useQuery } from '@tanstack/vue-query'
import {
  AtSign,
  Flame,
  Globe,
  Instagram,
  MapPin,
  MessageCircle,
  MessagesSquare,
  Megaphone,
  ThumbsUp,
  UserPlus,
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
import ImagePicker from '@/features/marketing/ImagePicker.vue'
import { marketingApi } from '@/lib/crm'
import { errorMessage, formatBRL } from '@/lib/format'

const props = defineProps({ open: { type: Boolean, default: false } })
const emit = defineEmits(['close', 'created'])
const toast = useToast()

const GOALS = [
  {
    key: 'whatsapp',
    icon: MessageCircle,
    title: 'Receber mensagens no WhatsApp',
    text: 'O anúncio abre uma conversa com a sua empresa. Ideal para serviço local.',
  },
  {
    key: 'leads',
    icon: UserPlus,
    title: 'Gerar cadastros (leads)',
    text: 'Formulário dentro do Facebook/Instagram. Cada lead entra direto no CRM.',
  },
  {
    key: 'traffic',
    icon: Globe,
    title: 'Levar pessoas ao site',
    text: 'Cliques para uma página (ex.: landing page com formulário do CRM).',
  },
  {
    key: 'awareness',
    icon: Megaphone,
    title: 'Ser conhecido na região',
    text: 'Alcançar o máximo de pessoas pelo menor custo.',
  },
  {
    key: 'page_likes',
    icon: ThumbsUp,
    title: 'Ganhar seguidores na Página',
    text: 'Curtidas na Página do Facebook. Bom para Página nova ganhar prova social.',
  },
  {
    key: 'post_engagement',
    icon: Flame,
    title: 'Turbinar uma publicação',
    text: 'Mais curtidas, comentários e compartilhamentos num post que já está na Página.',
  },
  {
    key: 'messenger',
    icon: MessagesSquare,
    title: 'Receber mensagens no Messenger',
    text: 'O anúncio abre uma conversa no Messenger da Página (só Facebook).',
  },
  {
    key: 'instagram_direct',
    icon: AtSign,
    title: 'Receber mensagens no Direct',
    text: 'O anúncio abre uma conversa no Direct do Instagram (só Instagram).',
  },
  {
    key: 'instagram_profile',
    icon: Instagram,
    title: 'Visitas ao perfil do Instagram',
    text: 'Leva as pessoas ao seu perfil para seguir e ver o conteúdo (só Instagram).',
  },
]
// Objetivos que só existem num canal: o back-end força os mesmos posicionamentos.
const FIXED_PLATFORMS = {
  page_likes: ['facebook'],
  messenger: ['facebook'],
  instagram_direct: ['instagram'],
  instagram_profile: ['instagram'],
}
const PLATFORM_LABEL = { facebook: 'Facebook', instagram: 'Instagram' }
const fixedPlatforms = computed(() => FIXED_PLATFORMS[form.goal] ?? null)
const isBoost = computed(() => form.goal === 'post_engagement')
const CTAS = [
  { value: 'LEARN_MORE', label: 'Saiba mais' },
  { value: 'CONTACT_US', label: 'Fale conosco' },
  { value: 'GET_QUOTE', label: 'Solicitar orçamento' },
  { value: 'SIGN_UP', label: 'Cadastre-se' },
  { value: 'SHOP_NOW', label: 'Comprar agora' },
]
const STEPS = ['Objetivo', 'Público', 'Orçamento', 'Anúncio', 'Revisão']

const step = ref(0)
const form = reactive({})
function reset() {
  step.value = 0
  previews.value = []
  Object.assign(form, {
    name: '',
    goal: 'whatsapp',
    cities: [],
    age_min: 18,
    age_max: 65,
    facebook: true,
    instagram: true,
    daily_budget: '20.00',
    start: '',
    end: '',
    media: [],
    primary_text: '',
    headline: '',
    description: '',
    link: '',
    cta: 'LEARN_MORE',
    lead_form_id: null,
    post_id: null,
  })
}
watch(
  () => props.open,
  (o) => o && reset(),
  { immediate: true },
)

// Cidades (busca na Meta, com espera para não chamar a cada tecla)
const cityQuery = ref('')
const cityResults = ref([])
let timer = null
watch(cityQuery, (q) => {
  clearTimeout(timer)
  if (q.trim().length < 2) {
    cityResults.value = []
    return
  }
  timer = setTimeout(async () => {
    try {
      cityResults.value = await marketingApi.geo(q.trim())
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }, 350)
})
function addCity(c) {
  if (!form.cities.some((x) => x.key === c.key)) {
    form.cities.push({ key: c.key, name: `${c.name} - ${c.region ?? ''}`, radius_km: 15 })
  }
  cityQuery.value = ''
  cityResults.value = []
}

const leadForms = useQuery({
  queryKey: ['marketing', 'lead-forms'],
  queryFn: marketingApi.leadForms,
  enabled: () => props.open && form.goal === 'leads',
})
// Publicações já feitas na Página (para turbinar)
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

const leadFormOptions = computed(() =>
  (leadForms.data.value ?? []).map((f) => ({ value: f.id, label: f.name })),
)

const days = computed(() => {
  if (!form.start || !form.end) return null
  const d = (new Date(form.end) - new Date(form.start)) / 86400000
  return d > 0 ? Math.ceil(d) : null
})

function body() {
  const toIso = (v) => (v ? new Date(v).toISOString() : null)
  return {
    name: form.name,
    goal: form.goal,
    daily_budget: form.daily_budget,
    cities: form.cities,
    age_min: Number(form.age_min),
    age_max: Number(form.age_max),
    platforms:
      fixedPlatforms.value ??
      [form.facebook && 'facebook', form.instagram && 'instagram'].filter(Boolean),
    start_time: toIso(form.start),
    end_time: toIso(form.end),
    media_id: isBoost.value ? null : form.media[0]?.id,
    post_id: isBoost.value ? form.post_id : null,
    primary_text: isBoost.value ? '' : form.primary_text,
    headline: form.headline || null,
    description: form.description || null,
    link: ['traffic', 'awareness'].includes(form.goal) ? form.link || null : null,
    cta: ['traffic', 'awareness'].includes(form.goal) ? form.cta : null,
    lead_form_id: form.goal === 'leads' ? form.lead_form_id : null,
  }
}

const stepError = computed(() => {
  if (step.value === 0 && form.name.trim().length < 3) return 'Dê um nome à campanha.'
  if (step.value === 1 && !fixedPlatforms.value && !form.facebook && !form.instagram)
    return 'Escolha onde anunciar.'
  if (step.value === 1 && Number(form.age_min) > Number(form.age_max)) return 'Idade inválida.'
  if (step.value === 2 && !(Number(form.daily_budget) >= 6)) return 'Mínimo de R$ 6,00 por dia.'
  if (step.value === 3 && isBoost.value) return form.post_id ? '' : 'Escolha a publicação.'
  if (step.value === 3) {
    if (!form.media.length) return 'Escolha a imagem do anúncio.'
    if (!form.primary_text.trim()) return 'Escreva o texto do anúncio.'
    if (['traffic', 'awareness'].includes(form.goal) && !form.link) return 'Informe o link.'
    if (form.goal === 'leads' && !form.lead_form_id) return 'Escolha o formulário.'
  }
  return ''
})

const previews = ref([])
const preview = useMutation({
  mutationFn: () => marketingApi.preview(body()),
  onSuccess: (data) => (previews.value = data),
  onError: (err) => toast.error(errorMessage(err)),
})
// A Meta devolve um <iframe>; usamos só o endereço dele num iframe nosso (sem v-html).
function iframeSrc(html) {
  const m = /src="([^"]+)"/.exec(html ?? '')
  return m ? m[1].replaceAll('&amp;', '&') : null
}

const create = useMutation({
  mutationFn: () => marketingApi.createCampaign(body()),
  onSuccess: (campaign) => {
    toast.success('Campanha criada pausada na Meta. Confira e clique em Ativar.')
    emit('created', campaign)
  },
  onError: (err) => toast.error(errorMessage(err)),
})
const goalLabel = computed(() => GOALS.find((g) => g.key === form.goal)?.title)
</script>

<template>
  <SlideOver :open="open" title="Nova campanha" width="max-w-3xl" @close="emit('close')">
    <div class="flex min-h-full flex-col">
      <div class="flex-1 p-5">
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

        <!-- 1. Objetivo -->
        <section v-if="step === 0" class="space-y-4">
          <BaseInput
            v-model="form.name"
            label="Nome da campanha"
            placeholder="Ex.: WhatsApp | Sites para clínicas | Dez"
            maxlength="200"
          />
          <fieldset>
            <legend class="mb-2 text-[13px] text-muted">O que você quer que aconteça?</legend>
            <div class="grid gap-3 sm:grid-cols-2">
              <label
                v-for="g in GOALS"
                :key="g.key"
                class="flex cursor-pointer gap-3 rounded-lg border p-3 transition-colors duration-fast"
                :class="
                  form.goal === g.key
                    ? 'border-brand bg-brand-soft'
                    : 'border-border hover:border-border-strong'
                "
              >
                <input v-model="form.goal" type="radio" :value="g.key" class="sr-only" />
                <component :is="g.icon" class="mt-0.5 size-5 shrink-0" aria-hidden="true" />
                <span>
                  <span class="block text-sm font-medium">{{ g.title }}</span>
                  <span class="block text-xs text-muted">{{ g.text }}</span>
                </span>
              </label>
            </div>
          </fieldset>
        </section>

        <!-- 2. Público -->
        <section v-else-if="step === 1" class="space-y-5">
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
          <div class="grid gap-4 sm:grid-cols-2">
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
          </div>
          <p class="text-xs text-muted">
            A Meta usa a idade como sugestão (Público Advantage+) e pode ampliar para achar mais
            resultados.
          </p>
          <p v-if="fixedPlatforms" class="text-xs text-muted">
            Este objetivo só existe no
            {{ fixedPlatforms.map((x) => PLATFORM_LABEL[x]).join(' e ') }}: o anúncio roda só lá.
          </p>
          <fieldset v-else>
            <legend class="mb-2 text-[13px] text-muted">Onde anunciar</legend>
            <div class="flex gap-6">
              <BaseCheckbox v-model="form.facebook" label="Facebook" />
              <BaseCheckbox v-model="form.instagram" label="Instagram" />
            </div>
          </fieldset>
        </section>

        <!-- 3. Orçamento -->
        <section v-else-if="step === 2" class="space-y-4">
          <MoneyInput v-model="form.daily_budget" label="Quanto investir por dia" />
          <p class="text-sm text-muted">
            ≈ {{ formatBRL(Number(form.daily_budget || 0) * 30) }} por mês se ficar ativa o mês
            inteiro.
            <template v-if="days">
              Neste período ({{ days }} dias): até
              {{ formatBRL(Number(form.daily_budget || 0) * days) }}.</template
            >
          </p>
          <div class="grid gap-4 sm:grid-cols-2">
            <BaseInput v-model="form.start" label="Início (opcional)" type="datetime-local" />
            <BaseInput v-model="form.end" label="Fim (opcional)" type="datetime-local" />
          </div>
        </section>

        <!-- 4. Anúncio -->
        <section v-else-if="step === 3 && isBoost" class="space-y-4">
          <BaseSelect
            v-model="form.post_id"
            label="Publicação da Página"
            :options="postOptions"
            placeholder="Escolha"
          />
          <p class="text-xs text-muted">
            Aparecem as publicações feitas pelo CRM no Facebook (Marketing › Publicações). O anúncio
            usa o post como está, com as curtidas e comentários que ele já tem.
          </p>
        </section>
        <section v-else-if="step === 3" class="space-y-4">
          <ImagePicker v-model="form.media" :max="1" label="Imagem (1080×1080 funciona em todos)" />
          <BaseTextarea
            v-model="form.primary_text"
            label="Texto principal"
            :rows="4"
            maxlength="2000"
            placeholder="Ex.: Seu site profissional em 7 dias, com formulário que manda o cliente direto para o seu WhatsApp."
          />
          <div class="grid gap-4 sm:grid-cols-2">
            <BaseInput v-model="form.headline" label="Título (opcional)" maxlength="255" />
            <BaseInput v-model="form.description" label="Descrição (opcional)" maxlength="255" />
          </div>
          <template v-if="['traffic', 'awareness'].includes(form.goal)">
            <div class="grid gap-4 sm:grid-cols-[2fr_1fr]">
              <BaseInput
                v-model="form.link"
                label="Link de destino"
                type="url"
                placeholder="https://seusite.com.br/?utm_source=facebook&utm_id={{campaign.id}}"
              />
              <BaseSelect v-model="form.cta" label="Botão" :options="CTAS" />
            </div>
            <p class="text-xs text-muted">
              Dica: inclua <code v-pre>utm_id={{ campaign.id }}</code> no link para o CRM ligar cada
              lead do site a esta campanha.
            </p>
          </template>
          <div v-if="form.goal === 'leads'">
            <BaseSelect
              v-model="form.lead_form_id"
              label="Formulário de cadastro (criado na Página)"
              :options="leadFormOptions"
              placeholder="Escolha"
            />
            <p class="mt-1.5 text-xs text-muted">
              Os formulários são criados na Central de Contas/Meta Business Suite. Os leads chegam
              ao CRM pelo webhook do Lead Ads.
            </p>
          </div>
          <p v-if="form.goal === 'page_likes'" class="text-xs text-muted">
            O anúncio mostra o botão “Curtir Página”. Use uma imagem que apresente a empresa.
          </p>
          <p
            v-if="['messenger', 'instagram_direct'].includes(form.goal)"
            class="text-xs text-muted"
          >
            O botão “Enviar mensagem” abre a conversa. Responda pela Caixa de entrada da Meta.
          </p>
          <p v-if="form.goal === 'instagram_profile'" class="text-xs text-muted">
            O anúncio leva ao perfil do Instagram ligado à Página.
          </p>
          <p v-if="form.goal === 'whatsapp'" class="text-xs text-muted">
            O botão “Enviar mensagem” abre o WhatsApp conectado à Página.
          </p>
        </section>

        <!-- 5. Revisão -->
        <section v-else class="space-y-4">
          <dl class="grid gap-2 rounded-lg border border-border p-4 text-sm sm:grid-cols-2">
            <div>
              <dt class="text-xs text-muted">Campanha</dt>
              <dd>{{ form.name }}</dd>
            </div>
            <div>
              <dt class="text-xs text-muted">Objetivo</dt>
              <dd>{{ goalLabel }}</dd>
            </div>
            <div>
              <dt class="text-xs text-muted">Público</dt>
              <dd>
                {{ form.cities.length ? form.cities.map((c) => c.name).join(', ') : 'Brasil' }} ·
                {{ form.age_min }}–{{ form.age_max }} anos
              </dd>
            </div>
            <div>
              <dt class="text-xs text-muted">Orçamento</dt>
              <dd>{{ formatBRL(form.daily_budget) }} por dia</dd>
            </div>
          </dl>
          <BaseButton
            variant="secondary"
            :loading="preview.isPending.value"
            @click="preview.mutate()"
          >
            Ver prévia da Meta
          </BaseButton>
          <div v-if="previews.length" class="grid gap-4 sm:grid-cols-2">
            <figure v-for="p in previews" :key="p.format" class="space-y-1">
              <figcaption class="text-xs text-muted">{{ p.label }}</figcaption>
              <p v-if="p.error" class="text-sm text-danger-fg">{{ p.error }}</p>
              <iframe
                v-else-if="iframeSrc(p.html)"
                :src="iframeSrc(p.html)"
                :title="`Prévia: ${p.label}`"
                class="h-[520px] w-full rounded-md border border-border"
                sandbox="allow-scripts allow-same-origin"
                loading="lazy"
              />
            </figure>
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
