<script setup>
/**
 * Assistente de IA (ADR-059). O histórico fica só neste navegador (sessionStorage) e vai inteiro
 * para a API a cada envio, sem alterações: o modelo precisa receber de volta exatamente o que
 * respondeu. Ações que gravam algo aparecem como "pendentes" e só rodam se você clicar em Executar.
 */
import { useMutation, useQuery } from '@tanstack/vue-query'
import { Bot, Check, Eraser, Send, Wrench, X } from 'lucide-vue-next'
import { computed, nextTick, ref, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import { useToast } from '@/composables/useToast'
import { renderMarkdown } from '@/features/docs/markdown'
import { assistantApi } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const STORAGE = 'crm:assistant'
const EXAMPLES = [
  'Quais oportunidades abertas estão paradas e o que faço com cada uma?',
  'Resuma o marketing dos últimos 30 dias: investimento, leads e custo por lead.',
  'Quais tarefas estão atrasadas? Monte um plano para hoje.',
  'Cadastre o contato Ana Souza, telefone +5534999990000, e crie uma tarefa de ligar amanhã.',
]

const toast = useToast()
const status = useQuery({ queryKey: ['assistant', 'status'], queryFn: assistantApi.status })
const labels = computed(() =>
  Object.fromEntries((status.data.value?.tools ?? []).map((t) => [t.name, t.label])),
)

function load() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(STORAGE) ?? 'null')
    if (saved && Array.isArray(saved.messages)) return saved
  } catch {
    // Sem armazenamento (aba privada): a conversa só vive nesta página.
  }
  return { messages: [], pending: [] }
}
const state = ref(load())
watch(
  state,
  (value) => {
    try {
      sessionStorage.setItem(STORAGE, JSON.stringify(value))
    } catch {
      // Ignora: sem armazenamento a conversa continua na memória.
    }
  },
  { deep: true },
)

const draft = ref('')
const scroller = ref(null)

// O histórico da API vira bolhas: textos do usuário e do assistente + chips das tools usadas.
const bubbles = computed(() => {
  const out = []
  for (const m of state.value.messages) {
    if (m.role === 'user' && typeof m.content === 'string') {
      out.push({ kind: 'user', text: m.content })
    } else if (m.role === 'assistant' && Array.isArray(m.content)) {
      for (const b of m.content) {
        if (b.type === 'text' && b.text?.trim()) {
          out.push({ kind: 'assistant', html: renderMarkdown(b.text).html })
        } else if (b.type === 'tool_use') {
          out.push({ kind: 'tool', text: labels.value[b.name] ?? b.name })
        }
      }
    }
  }
  return out
})

async function scrollDown() {
  await nextTick()
  scroller.value?.scrollTo({ top: scroller.value.scrollHeight, behavior: 'smooth' })
}

const send = useMutation({
  mutationFn: (body) => assistantApi.chat(body),
  onSuccess: (data) => {
    state.value = { messages: data.messages, pending: data.pending }
    scrollDown()
  },
  onError: (err) => toast.error(errorMessage(err)),
})

const waiting = computed(() => state.value.pending.length > 0)

function submit(text = draft.value) {
  const content = text.trim()
  if (!content || send.isPending.value || waiting.value) return
  const messages = [...state.value.messages, { role: 'user', content }]
  // Mostra a pergunta na hora; se der erro, ela continua no rascunho.
  state.value = { messages, pending: [] }
  draft.value = ''
  scrollDown()
  send.mutate(
    { messages },
    {
      onError: () => {
        state.value = { messages: messages.slice(0, -1), pending: [] }
        draft.value = content
      },
    },
  )
}

function decide(approve) {
  const ids = approve ? state.value.pending.map((p) => p.id) : []
  send.mutate({ messages: state.value.messages, approve: ids })
}

function reset() {
  state.value = { messages: [], pending: [] }
}

function onKey(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    submit()
  }
}

// Nomes dos campos das tools (em inglês na API) para mostrar na confirmação.
const FIELDS = {
  name: 'nome',
  phone: 'telefone',
  email: 'e-mail',
  company: 'empresa',
  city: 'cidade',
  state: 'UF',
  notes: 'observações',
  tags: 'tags',
  title: 'título',
  body: 'texto',
  due_date: 'prazo',
  kind: 'tipo',
  value: 'valor',
  mrr: 'MRR',
  stage: 'etapa',
  contact_id: 'contato',
  opportunity_id: 'oportunidade',
  campaign_id: 'campanha',
  prompt: 'pedido',
}

function describe(input) {
  return Object.entries(input)
    .filter(([k, v]) => v !== null && v !== '' && k !== 'confirm')
    .map(([k, v]) => `${FIELDS[k] ?? k}: ${Array.isArray(v) ? v.join(', ') : v}`)
    .join(' · ')
}

scrollDown()
</script>

<template>
  <div class="mx-auto flex h-[calc(100vh-7rem)] max-w-3xl flex-col">
    <header class="flex items-center gap-3 pb-4">
      <div>
        <h1 class="text-lg font-medium">Assistente IA</h1>
        <p class="text-sm text-muted">
          Consulta e monta registros no CRM. Ações que gravam algo pedem sua confirmação.
        </p>
      </div>
      <BaseButton
        v-if="state.messages.length"
        variant="ghost"
        size="sm"
        class="ml-auto"
        @click="reset"
      >
        <Eraser class="size-4" aria-hidden="true" /> Nova conversa
      </BaseButton>
    </header>

    <div
      v-if="status.data.value && !status.data.value.configured"
      role="alert"
      class="mb-4 rounded-md border border-warning/30 bg-warning-soft px-3 py-2.5 text-[13px] text-warning-fg"
    >
      Configure a <code>ANTHROPIC_API_KEY</code> no <code>.env</code> do servidor para usar o
      assistente.
    </div>

    <div
      ref="scroller"
      class="flex-1 space-y-3 overflow-y-auto rounded-lg border border-border p-4"
      aria-live="polite"
    >
      <EmptyState
        v-if="!bubbles.length"
        :icon="Bot"
        title="Como posso ajudar?"
        description="Pergunte sobre contatos, pipeline, tarefas, contratos ou campanhas."
      >
        <div class="grid w-full gap-2 text-left sm:grid-cols-2">
          <button
            v-for="ex in EXAMPLES"
            :key="ex"
            type="button"
            class="rounded-md border border-border px-3 py-2 text-left text-[13px] text-muted transition-colors duration-150 hover:border-border-strong hover:text-fg"
            @click="submit(ex)"
          >
            {{ ex }}
          </button>
        </div>
      </EmptyState>

      <template v-for="(b, i) in bubbles" :key="i">
        <div v-if="b.kind === 'user'" class="flex justify-end">
          <p class="max-w-[85%] whitespace-pre-wrap rounded-lg bg-surface px-3 py-2 text-sm">
            {{ b.text }}
          </p>
        </div>
        <p v-else-if="b.kind === 'tool'" class="flex items-center gap-1.5 text-xs text-muted">
          <Wrench class="size-3.5" aria-hidden="true" /> {{ b.text }}
        </p>
        <!-- eslint-disable-next-line vue/no-v-html -- markdown renderizado com escape (docs/markdown.js) -->
        <div v-else class="assistant-text max-w-[95%] text-sm" v-html="b.html" />
      </template>

      <p v-if="send.isPending.value" class="text-sm text-muted motion-safe:animate-pulse">
        Pensando…
      </p>

      <div
        v-if="waiting && !send.isPending.value"
        class="space-y-2 rounded-md border border-border-strong p-3"
      >
        <p class="text-sm font-medium">Confirme antes de executar:</p>
        <ul class="space-y-1 text-[13px]">
          <li v-for="p in state.pending" :key="p.id">
            <span class="font-medium">{{ p.label }}</span>
            <span class="text-muted"> — {{ describe(p.input) }}</span>
          </li>
        </ul>
        <div class="flex gap-2">
          <BaseButton size="sm" @click="decide(true)">
            <Check class="size-4" aria-hidden="true" /> Executar
          </BaseButton>
          <BaseButton size="sm" variant="ghost" @click="decide(false)">
            <X class="size-4" aria-hidden="true" /> Não executar
          </BaseButton>
        </div>
      </div>
    </div>

    <form class="mt-3 flex items-end gap-2" @submit.prevent="submit()">
      <label for="assistant-input" class="sr-only">Mensagem para o assistente</label>
      <textarea
        id="assistant-input"
        v-model="draft"
        rows="2"
        :disabled="waiting"
        :placeholder="waiting ? 'Confirme ou recuse a ação acima' : 'Escreva sua pergunta…'"
        class="block w-full resize-none rounded-md border border-border bg-bg px-3 py-2 text-sm font-light text-fg transition-[border-color,box-shadow] duration-150 placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10 disabled:opacity-60"
        @keydown="onKey"
      />
      <BaseButton
        type="submit"
        :loading="send.isPending.value"
        :disabled="!draft.trim() || waiting"
        aria-label="Enviar"
      >
        <Send class="size-4" aria-hidden="true" />
      </BaseButton>
    </form>
    <p class="mt-1 text-xs text-subtle">
      Enter envia, Shift+Enter quebra linha. A conversa fica só nesta aba.
    </p>
  </div>
</template>

<style scoped>
.assistant-text :deep(p) {
  margin: 0.4rem 0;
}
.assistant-text :deep(ul),
.assistant-text :deep(ol) {
  margin: 0.4rem 0;
  padding-left: 1.25rem;
  list-style: disc;
}
.assistant-text :deep(ol) {
  list-style: decimal;
}
.assistant-text :deep(h2),
.assistant-text :deep(h3) {
  margin: 0.75rem 0 0.25rem;
  font-weight: 500;
}
.assistant-text :deep(a) {
  color: rgb(var(--color-brand));
  text-decoration: underline;
}
.assistant-text :deep(code) {
  font-size: 0.85em;
}
.assistant-text :deep(table) {
  font-size: 0.85em;
  border-collapse: collapse;
}
.assistant-text :deep(td),
.assistant-text :deep(th) {
  border: 1px solid rgb(var(--color-border, 237 238 241));
  padding: 0.25rem 0.5rem;
}
</style>
