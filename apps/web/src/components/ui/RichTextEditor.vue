<script setup>
/**
 * Editor de texto rico (TipTap) para templates e contratos.
 * Barra com negrito, itálico, títulos, listas, alinhamento e "Inserir variável".
 * v-model = HTML. A API sanitiza de novo ao salvar (não confie só no front).
 */
import TextAlign from '@tiptap/extension-text-align'
import StarterKit from '@tiptap/starter-kit'
import { EditorContent, useEditor } from '@tiptap/vue-3'
import {
  AlignCenter,
  AlignJustify,
  AlignLeft,
  Bold,
  Heading1,
  Heading2,
  Italic,
  List,
  ListOrdered,
  Minus,
  Redo2,
  Underline,
  Undo2,
} from 'lucide-vue-next'
import { onBeforeUnmount, watch } from 'vue'

const model = defineModel({ type: String, default: '' })
const props = defineProps({
  /** [{ key, label }] — chips de variáveis ({{chave}}) */
  variables: { type: Array, default: () => [] },
  /** [{ id, title, body_html }] — cláusulas reutilizáveis */
  clauses: { type: Array, default: () => [] },
  ariaLabel: { type: String, default: 'Texto do contrato' },
  minHeight: { type: String, default: '420px' },
})

const editor = useEditor({
  content: model.value,
  extensions: [StarterKit, TextAlign.configure({ types: ['heading', 'paragraph'] })],
  editorProps: {
    attributes: {
      class: 'contract-doc focus:outline-none',
      'aria-label': props.ariaLabel,
      role: 'textbox',
      'aria-multiline': 'true',
    },
  },
  onUpdate: ({ editor: e }) => {
    model.value = e.getHTML()
  },
})

// Conteúdo trocado por fora (ex.: carregou outro template)
watch(model, (html) => {
  if (editor.value && html !== editor.value.getHTML()) {
    editor.value.commands.setContent(html ?? '', { emitUpdate: false })
  }
})
onBeforeUnmount(() => editor.value?.destroy())

const chain = () => editor.value.chain().focus()
const buttons = [
  { icon: Bold, label: 'Negrito', run: () => chain().toggleBold().run(), active: 'bold' },
  { icon: Italic, label: 'Itálico', run: () => chain().toggleItalic().run(), active: 'italic' },
  {
    icon: Underline,
    label: 'Sublinhado',
    run: () => chain().toggleUnderline().run(),
    active: 'underline',
  },
  {
    icon: Heading1,
    label: 'Título',
    run: () => chain().toggleHeading({ level: 1 }).run(),
    active: ['heading', { level: 1 }],
  },
  {
    icon: Heading2,
    label: 'Subtítulo (cláusula)',
    run: () => chain().toggleHeading({ level: 2 }).run(),
    active: ['heading', { level: 2 }],
  },
  { icon: List, label: 'Lista', run: () => chain().toggleBulletList().run(), active: 'bulletList' },
  {
    icon: ListOrdered,
    label: 'Lista numerada',
    run: () => chain().toggleOrderedList().run(),
    active: 'orderedList',
  },
  {
    icon: AlignLeft,
    label: 'Alinhar à esquerda',
    run: () => chain().setTextAlign('left').run(),
    active: { textAlign: 'left' },
  },
  {
    icon: AlignCenter,
    label: 'Centralizar',
    run: () => chain().setTextAlign('center').run(),
    active: { textAlign: 'center' },
  },
  {
    icon: AlignJustify,
    label: 'Justificar',
    run: () => chain().setTextAlign('justify').run(),
    active: { textAlign: 'justify' },
  },
  { icon: Minus, label: 'Linha divisória', run: () => chain().setHorizontalRule().run() },
  { icon: Undo2, label: 'Desfazer', run: () => chain().undo().run() },
  { icon: Redo2, label: 'Refazer', run: () => chain().redo().run() },
]

function isActive(b) {
  if (!b.active || !editor.value) return false
  return Array.isArray(b.active)
    ? editor.value.isActive(...b.active)
    : editor.value.isActive(b.active)
}

function insertVariable(event) {
  const key = event.target.value
  event.target.value = ''
  if (key) chain().insertContent(`{{${key}}}`).run()
}

function insertClause(event) {
  const clause = props.clauses.find((c) => c.id === event.target.value)
  event.target.value = ''
  if (clause) chain().insertContent(clause.body_html).run()
}
</script>

<template>
  <div class="rounded-lg border border-border bg-bg focus-within:border-brand">
    <div
      class="sticky top-0 z-10 flex flex-wrap items-center gap-0.5 rounded-t-lg border-b border-border bg-surface px-2 py-1.5"
      role="toolbar"
      aria-label="Formatação"
    >
      <button
        v-for="b in buttons"
        :key="b.label"
        type="button"
        class="rounded p-1.5 transition-colors duration-fast"
        :class="
          isActive(b)
            ? 'bg-brand-soft text-brand'
            : 'text-muted hover:bg-surface-muted hover:text-fg'
        "
        :aria-label="b.label"
        :aria-pressed="b.active ? isActive(b) : undefined"
        :title="b.label"
        @click="b.run"
      >
        <component :is="b.icon" class="size-4" aria-hidden="true" />
      </button>
      <select
        v-if="variables.length"
        class="ml-auto h-7 max-w-[200px] rounded-md border border-border bg-bg px-2 text-xs font-light"
        aria-label="Inserir variável"
        @change="insertVariable"
      >
        <option value="">Inserir variável…</option>
        <option v-for="v in variables" :key="v.key" :value="v.key">{{ v.label }}</option>
      </select>
      <select
        v-if="clauses.length"
        class="h-7 max-w-[180px] rounded-md border border-border bg-bg px-2 text-xs font-light"
        aria-label="Inserir cláusula"
        @change="insertClause"
      >
        <option value="">Inserir cláusula…</option>
        <option v-for="c in clauses" :key="c.id" :value="c.id">{{ c.title }}</option>
      </select>
    </div>
    <EditorContent :editor="editor" class="px-8 py-6" :style="{ minHeight }" />
  </div>
</template>
