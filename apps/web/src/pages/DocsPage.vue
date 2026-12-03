<script setup>
/**
 * Documentação do CRM: tudo o que a plataforma faz e como configurar.
 * O conteúdo vem de `features/docs/content/*.md`; a seção aberta fica na URL (?secao=...),
 * então dá para mandar o link direto de uma parte.
 */
import { ChevronLeft, ChevronRight, Search } from 'lucide-vue-next'
import { computed, nextTick, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { renderMarkdown } from '@/features/docs/markdown'
import { DOC_SECTIONS, normalize } from '@/features/docs/sections'

const route = useRoute()
const router = useRouter()

const query = ref('')
const contentEl = ref(null)

const current = computed(
  () => DOC_SECTIONS.find((s) => s.id === route.query.secao) ?? DOC_SECTIONS[0],
)
const rendered = computed(() => renderMarkdown(current.value.source))
const index = computed(() => DOC_SECTIONS.indexOf(current.value))
const prev = computed(() => DOC_SECTIONS[index.value - 1])
const next = computed(() => DOC_SECTIONS[index.value + 1])

// Busca: seções cujo título ou texto contém todas as palavras digitadas.
const filtered = computed(() => {
  const words = normalize(query.value).split(/\s+/).filter(Boolean)
  if (!words.length) return DOC_SECTIONS
  return DOC_SECTIONS.filter((s) => {
    const text = normalize(`${s.title} ${s.source}`)
    return words.every((w) => text.includes(w))
  })
})

function open(id, hash) {
  router.push({ query: { secao: id }, hash: hash ? `#${hash}` : undefined })
}

// Ao trocar de seção: volta ao topo, ou rola até o título pedido (#ancora).
watch(
  () => [route.query.secao, route.hash],
  async () => {
    await nextTick()
    const target = route.hash ? document.getElementById(route.hash.slice(1)) : null
    if (target) target.scrollIntoView({ block: 'start' })
    else window.scrollTo({ top: 0 })
  },
)

// Links dentro do texto: internos pelo router (sem recarregar a página), âncoras para a seção
// certa. Links externos abrem em nova aba (já vêm com target="_blank").
function onContentClick(event) {
  const a = event.target.closest('a')
  if (!a || event.metaKey || event.ctrlKey || event.shiftKey) return
  const href = a.getAttribute('href') || ''
  if (href.startsWith('#')) {
    event.preventDefault()
    const id = href.slice(1)
    if (DOC_SECTIONS.some((s) => s.id === id)) open(id)
    else document.getElementById(id)?.scrollIntoView({ block: 'start' })
  } else if (href.startsWith('/') && !href.startsWith('/docs') && !href.startsWith('/api')) {
    event.preventDefault()
    router.push(href)
  }
}
</script>

<template>
  <div class="page">
    <header class="mb-6">
      <h1 class="page-title">Documentação</h1>
      <p class="mt-1 max-w-2xl text-sm text-muted">
        Tudo o que o CRM faz e como configurar cada parte, passo a passo.
      </p>
    </header>

    <div
      class="grid gap-8 lg:grid-cols-[240px_minmax(0,1fr)] xl:grid-cols-[240px_minmax(0,1fr)_200px]"
    >
      <!-- Índice das seções -->
      <aside class="lg:sticky lg:top-20 lg:self-start">
        <label class="relative block">
          <span class="sr-only">Buscar na documentação</span>
          <Search
            class="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-subtle"
            aria-hidden="true"
          />
          <input
            v-model="query"
            type="search"
            placeholder="Buscar (ex.: token, backup)"
            class="block h-9 w-full rounded-md border border-border bg-bg pl-9 pr-3 text-sm font-light text-fg placeholder:text-subtle hover:border-border-strong focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
          />
        </label>
        <!-- No celular: escolher a seção numa lista suspensa (a lista inteira empurraria o texto). -->
        <label v-if="!query" class="mt-3 block lg:hidden">
          <span class="sr-only">Seção</span>
          <select
            :value="current.id"
            class="block h-10 w-full rounded-md border border-border bg-bg px-3 text-sm text-fg focus:border-brand focus:outline-none focus:ring-4 focus:ring-brand/10"
            @change="open($event.target.value)"
          >
            <option v-for="s in DOC_SECTIONS" :key="s.id" :value="s.id">{{ s.title }}</option>
          </select>
        </label>
        <nav aria-label="Seções da documentação" class="mt-3" :class="!query && 'hidden lg:block'">
          <ul class="space-y-0.5">
            <li v-for="s in filtered" :key="s.id">
              <button
                type="button"
                class="flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-left text-[13.5px] transition-colors duration-fast"
                :class="
                  s.id === current.id
                    ? 'bg-brand-soft text-brand-fg'
                    : 'text-muted hover:bg-surface-muted hover:text-fg'
                "
                :aria-current="s.id === current.id ? 'page' : undefined"
                @click="open(s.id)"
              >
                <component
                  :is="s.icon"
                  class="size-4 shrink-0"
                  :stroke-width="1.6"
                  aria-hidden="true"
                />
                {{ s.title }}
              </button>
            </li>
          </ul>
          <p v-if="!filtered.length" class="px-2.5 py-2 text-sm text-muted">
            Nada encontrado para “{{ query }}”.
          </p>
        </nav>
      </aside>

      <!-- Conteúdo -->
      <article class="min-w-0">
        <!-- eslint-disable-next-line vue/no-v-html -- HTML gerado do nosso markdown, já escapado -->
        <div ref="contentEl" class="doc-content" @click="onContentClick" v-html="rendered.html" />

        <nav
          aria-label="Navegar entre seções"
          class="mt-10 flex flex-wrap justify-between gap-3 border-t border-border pt-5"
        >
          <button
            v-if="prev"
            type="button"
            class="flex items-center gap-1.5 text-sm text-muted hover:text-fg"
            @click="open(prev.id)"
          >
            <ChevronLeft class="size-4" aria-hidden="true" /> {{ prev.title }}
          </button>
          <span v-else />
          <button
            v-if="next"
            type="button"
            class="flex items-center gap-1.5 text-sm text-muted hover:text-fg"
            @click="open(next.id)"
          >
            {{ next.title }} <ChevronRight class="size-4" aria-hidden="true" />
          </button>
        </nav>
      </article>

      <!-- Nesta seção -->
      <aside
        v-if="rendered.headings.length > 1"
        class="hidden xl:sticky xl:top-20 xl:block xl:self-start"
        aria-label="Nesta seção"
      >
        <p class="mb-2 text-xs uppercase tracking-wide text-subtle">Nesta seção</p>
        <ul class="space-y-1 border-l border-border">
          <li v-for="h in rendered.headings" :key="h.id">
            <a
              :href="`#${h.id}`"
              class="-ml-px block border-l border-transparent py-0.5 text-[13px] text-muted hover:border-border-strong hover:text-fg"
              :class="h.level === 3 ? 'pl-6' : 'pl-3'"
              @click.prevent="open(current.id, h.id)"
              >{{ h.text }}</a
            >
          </li>
        </ul>
      </aside>
    </div>
  </div>
</template>

<style scoped>
/* Tipografia do texto da documentação (o HTML vem do markdown, por isso :deep). */
.doc-content {
  max-width: 46rem;
  font-size: 14.5px;
  line-height: 1.7;
  color: rgb(var(--color-fg));
}
.doc-content :deep(h2) {
  margin: 2.25rem 0 0.75rem;
  font-size: 1.25rem;
  font-weight: 500;
  scroll-margin-top: 5rem;
}
.doc-content :deep(h2:first-child) {
  margin-top: 0;
}
.doc-content :deep(h3) {
  margin: 1.75rem 0 0.5rem;
  font-size: 1rem;
  font-weight: 500;
  scroll-margin-top: 5rem;
}
.doc-content :deep(p) {
  margin: 0.6rem 0;
}
.doc-content :deep(ul),
.doc-content :deep(ol) {
  margin: 0.6rem 0;
  padding-left: 1.4rem;
}
.doc-content :deep(ul) {
  list-style: disc;
}
.doc-content :deep(ol) {
  list-style: decimal;
}
.doc-content :deep(li) {
  margin: 0.2rem 0;
}
.doc-content :deep(li > ol),
.doc-content :deep(li > ul) {
  margin: 0.2rem 0;
}
.doc-content :deep(a) {
  color: rgb(var(--color-info-fg));
  text-decoration: underline;
  text-underline-offset: 2px;
}
.doc-content :deep(strong) {
  font-weight: 500;
}
.doc-content :deep(code) {
  border-radius: 4px;
  background: rgb(var(--color-surface-muted));
  padding: 0.1rem 0.35rem;
  font-size: 0.85em;
  word-break: break-word;
}
.doc-content :deep(pre) {
  margin: 0.9rem 0;
  overflow-x: auto;
  border: 1px solid rgb(var(--color-border));
  border-radius: 8px;
  background: rgb(var(--color-surface));
  padding: 0.85rem 1rem;
  font-size: 12.5px;
  line-height: 1.55;
}
.doc-content :deep(pre code) {
  background: none;
  padding: 0;
  word-break: normal;
}
.doc-content :deep(blockquote) {
  margin: 1rem 0;
  border-left: 3px solid rgb(var(--color-info));
  border-radius: 0 6px 6px 0;
  background: rgb(var(--color-info-soft));
  padding: 0.6rem 0.9rem;
  color: rgb(var(--color-fg));
}
.doc-content :deep(hr) {
  margin: 2rem 0;
  border-color: rgb(var(--color-border));
}
.doc-content :deep(.doc-table) {
  margin: 0.9rem 0;
  overflow-x: auto;
  border: 1px solid rgb(var(--color-border));
  border-radius: 8px;
}
.doc-content :deep(table) {
  width: 100%;
  border-collapse: collapse;
  font-size: 13.5px;
}
.doc-content :deep(th) {
  background: rgb(var(--color-surface));
  text-align: left;
  font-weight: 500;
}
.doc-content :deep(th),
.doc-content :deep(td) {
  border-bottom: 1px solid rgb(var(--color-border));
  padding: 0.5rem 0.75rem;
  vertical-align: top;
}
.doc-content :deep(tr:last-child td) {
  border-bottom: 0;
}
</style>
