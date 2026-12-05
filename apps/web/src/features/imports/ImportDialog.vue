<script setup>
/**
 * Importar CSV em 3 passos: arquivo → mapear colunas → pré-visualizar (sem gravar) → importar.
 * O arquivo é lido no navegador; a API recebe as linhas já mapeadas (ADR-018).
 */
import { useQuery, useQueryClient } from '@tanstack/vue-query'
import { CircleAlert, CircleCheck, FileUp } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import { useToast } from '@/composables/useToast'
import { COMPANY_TEMPLATE, IMPORT_FIELDS, guessMapping, mapRows } from '@/features/imports/fields'
import { downloadCsv, parseCsvWithHeader } from '@/lib/csv'
import { customFieldsApi, importsApi } from '@/lib/crm'
import { CONTACT_STATUS, errorMessage } from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  /** contacts | companies */
  entity: { type: String, required: true },
})
const emit = defineEmits(['close'])

const MAX_ROWS = 5000
const toast = useToast()
const qc = useQueryClient()

const step = ref('file') // file | map | preview | done
const fileName = ref('')
const headers = ref([])
const rawRows = ref([])
const mapping = ref({})
const onDuplicate = ref('skip')
const extraTags = ref('')
const defaultStatus = ref(null)
const report = ref(null)
const running = ref(false)
const dragging = ref(false)

const label = computed(() => (props.entity === 'contacts' ? 'contatos' : 'empresas'))
const toImport = computed(() => (report.value ? report.value.created + report.value.updated : 0))
const unitLabel = computed(() =>
  toImport.value === 1 ? (props.entity === 'contacts' ? 'contato' : 'empresa') : label.value,
)
const cfEntity = computed(() => (props.entity === 'contacts' ? 'contact' : 'company'))
const { data: customFields } = useQuery({
  queryKey: computed(() => ['custom-fields', cfEntity.value]),
  queryFn: () => customFieldsApi.list({ entity: cfEntity.value }),
})

const fields = computed(() => [
  ...IMPORT_FIELDS[props.entity],
  ...(customFields.value ?? []).map((f) => ({
    key: `cf_${f.key}`,
    label: `${f.label} (personalizado)`,
    aliases: [f.key],
  })),
])
const fieldOptions = computed(() => [
  { value: '', label: '— Ignorar coluna —' },
  ...fields.value.map((f) => ({ value: f.key, label: f.label })),
])
const hasName = computed(() =>
  Object.values(mapping.value).some((k) => k === 'name' || k === 'legal_name'),
)

watch(
  () => props.open,
  (open) => {
    if (open) {
      step.value = 'file'
      fileName.value = ''
      headers.value = []
      rawRows.value = []
      report.value = null
      extraTags.value = ''
      defaultStatus.value = null
      onDuplicate.value = 'skip'
    }
  },
)

async function readFile(file) {
  if (!file) return
  if (!/\.(csv|txt)$/i.test(file.name)) {
    toast.error('Envie um arquivo .csv (no Excel: Salvar como → CSV).')
    return
  }
  let text = await file.text()
  // Planilhas antigas do Excel salvam em Windows-1252: acentos viram "�". Relemos nesse caso.
  if (text.includes('�')) {
    text = new TextDecoder('windows-1252').decode(await file.arrayBuffer())
  }
  const parsed = parseCsvWithHeader(text)
  if (!parsed.rows.length) {
    toast.error('Não encontrei linhas no arquivo. A primeira linha deve ser o cabeçalho.')
    return
  }
  if (parsed.rows.length > MAX_ROWS) {
    toast.error(`O arquivo tem ${parsed.rows.length} linhas; o máximo é ${MAX_ROWS} por vez.`)
    return
  }
  fileName.value = file.name
  headers.value = parsed.headers
  rawRows.value = parsed.rows
  mapping.value = guessMapping(parsed.headers, fields.value)
  step.value = 'map'
}

function onDrop(event) {
  dragging.value = false
  readFile(event.dataTransfer?.files?.[0])
}

function body(dryRun) {
  return {
    rows: mapRows(rawRows.value, mapping.value),
    dry_run: dryRun,
    on_duplicate: onDuplicate.value,
    tags: extraTags.value
      .split(',')
      .map((t) => t.trim())
      .filter(Boolean),
    status: props.entity === 'contacts' ? defaultStatus.value : null,
  }
}

async function run(dryRun) {
  running.value = true
  try {
    report.value = await importsApi.run(props.entity, body(dryRun))
    step.value = dryRun ? 'preview' : 'done'
    if (!dryRun) {
      qc.invalidateQueries({ queryKey: [props.entity] })
      qc.invalidateQueries({ queryKey: ['companies'] })
      qc.invalidateQueries({ queryKey: ['tags'] })
    }
  } catch (err) {
    toast.error(errorMessage(err))
  } finally {
    running.value = false
  }
}

const sample = computed(() => rawRows.value[0] ?? {})
const statusOptions = Object.entries(CONTACT_STATUS).map(([value, s]) => ({
  value,
  label: s.label,
}))
const duplicateOptions = computed(() => [
  { value: 'skip', label: 'Pular (manter o que já existe)' },
  { value: 'update', label: 'Atualizar o cadastro existente' },
  ...(props.entity === 'contacts' ? [{ value: 'create', label: 'Criar mesmo assim' }] : []),
])
</script>

<template>
  <BaseDialog :open="open" :title="`Importar ${label}`" width="max-w-3xl" @close="emit('close')">
    <!-- 1. Arquivo -->
    <div v-if="step === 'file'">
      <label
        class="flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed px-6 py-12 text-center transition-colors duration-fast"
        :class="
          dragging ? 'border-brand bg-brand-soft/50' : 'border-border-strong hover:border-brand'
        "
        @dragover.prevent="dragging = true"
        @dragleave="dragging = false"
        @drop.prevent="onDrop"
      >
        <FileUp class="mb-3 size-6 text-brand" aria-hidden="true" />
        <span class="text-sm text-fg">Arraste o arquivo CSV aqui ou clique para escolher</span>
        <span class="mt-1 text-xs text-muted">
          Primeira linha com os nomes das colunas · até {{ MAX_ROWS }} linhas · separador ; ou ,
        </span>
        <input
          type="file"
          accept=".csv,text/csv,.txt"
          class="sr-only"
          @change="(e) => readFile(e.target.files?.[0])"
        />
      </label>
      <p class="mt-3 text-xs text-muted">
        Dica: exporte da planilha com “Salvar como → CSV”. Nada é gravado antes da pré-visualização.
        <button
          v-if="entity === 'companies'"
          type="button"
          class="text-brand-fg hover:underline"
          @click="downloadCsv('modelo-empresas.csv', COMPANY_TEMPLATE)"
        >
          Baixar planilha modelo
        </button>
      </p>
    </div>

    <!-- 2. Mapeamento -->
    <div v-else-if="step === 'map'" class="space-y-5">
      <p class="text-sm text-muted">
        <span class="text-fg">{{ fileName }}</span> · {{ rawRows.length }} linhas. Diga qual campo
        do CRM corresponde a cada coluna.
      </p>
      <div class="max-h-[42vh] overflow-y-auto rounded-lg border border-border">
        <table class="w-full text-sm">
          <thead class="sticky top-0 bg-surface text-left text-xs text-muted">
            <tr>
              <th scope="col" class="px-3 py-2 font-normal">Coluna do arquivo</th>
              <th scope="col" class="px-3 py-2 font-normal">Exemplo</th>
              <th scope="col" class="px-3 py-2 font-normal">Campo no CRM</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="h in headers" :key="h" class="border-t border-border">
              <td class="px-3 py-2">{{ h }}</td>
              <td class="max-w-[200px] truncate px-3 py-2 text-muted">{{ sample[h] }}</td>
              <td class="px-3 py-1.5">
                <BaseSelect
                  v-model="mapping[h]"
                  size="sm"
                  :options="fieldOptions"
                  :aria-label="`Campo para a coluna ${h}`"
                />
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <div class="grid gap-4 sm:grid-cols-3">
        <BaseSelect v-model="onDuplicate" label="Se já existir" :options="duplicateOptions" />
        <BaseInput
          v-model="extraTags"
          label="Tags para todos"
          placeholder="importado, evento-nov"
        />
        <BaseSelect
          v-if="entity === 'contacts'"
          v-model="defaultStatus"
          label="Status (se vazio)"
          placeholder="Lead (padrão)"
          :options="statusOptions"
        />
      </div>
      <p v-if="!hasName" class="text-xs text-danger-fg">Mapeie a coluna do nome para continuar.</p>
      <div class="flex justify-between gap-2">
        <BaseButton variant="ghost" @click="step = 'file'">Voltar</BaseButton>
        <BaseButton :disabled="!hasName" :loading="running" @click="run(true)">
          Pré-visualizar
        </BaseButton>
      </div>
    </div>

    <!-- 3. Pré-visualização / 4. Resultado -->
    <div v-else-if="report" class="space-y-5">
      <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div class="rounded-lg border border-border p-3">
          <p class="text-xs text-muted">{{ step === 'done' ? 'Criados' : 'Serão criados' }}</p>
          <p class="metric mt-1 text-2xl">{{ report.created }}</p>
        </div>
        <div class="rounded-lg border border-border p-3">
          <p class="text-xs text-muted">
            {{ step === 'done' ? 'Atualizados' : 'Serão atualizados' }}
          </p>
          <p class="metric mt-1 text-2xl">{{ report.updated }}</p>
        </div>
        <div class="rounded-lg border border-border p-3">
          <p class="text-xs text-muted">Já existiam (pulados)</p>
          <p class="metric mt-1 text-2xl">{{ report.skipped }}</p>
        </div>
        <div class="rounded-lg border border-border p-3">
          <p class="text-xs text-muted">Com erro</p>
          <p class="metric mt-1 text-2xl" :class="report.errors.length ? 'text-danger-fg' : ''">
            {{ report.errors.length }}
          </p>
        </div>
      </div>

      <div
        v-if="report.errors.length"
        class="max-h-[30vh] overflow-y-auto rounded-lg border border-border"
      >
        <table class="w-full text-sm">
          <thead class="sticky top-0 bg-surface text-left text-xs text-muted">
            <tr>
              <th scope="col" class="px-3 py-2 font-normal">Linha</th>
              <th scope="col" class="px-3 py-2 font-normal">Problema</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="e in report.errors" :key="e.row" class="border-t border-border align-top">
              <td class="px-3 py-2 tabular-nums text-muted">{{ e.row + 1 }}</td>
              <td class="px-3 py-2">
                {{ e.message }}
                <span
                  v-for="(msg, field) in e.fields"
                  :key="field"
                  class="block text-xs text-muted"
                >
                  {{ field }}: {{ msg }}
                </span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-if="report.errors.length && step === 'preview'" class="text-xs text-muted">
        As linhas com erro serão ignoradas; o resto pode ser importado agora. (A linha 1 é o
        cabeçalho.)
      </p>

      <p v-if="step === 'done'" class="flex items-center gap-2 text-sm text-success-fg">
        <CircleCheck class="size-4" aria-hidden="true" /> Importação concluída.
      </p>
      <p
        v-else-if="!report.created && !report.updated"
        class="flex items-center gap-2 text-sm text-warning-fg"
      >
        <CircleAlert class="size-4" aria-hidden="true" /> Nada a importar com essas opções.
      </p>

      <div class="flex justify-between gap-2">
        <BaseButton v-if="step === 'preview'" variant="ghost" @click="step = 'map'"
          >Voltar</BaseButton
        >
        <span v-else />
        <BaseButton v-if="step === 'done'" @click="emit('close')">Fechar</BaseButton>
        <BaseButton
          v-else
          :disabled="!report.created && !report.updated"
          :loading="running"
          @click="run(false)"
        >
          Importar {{ toImport }} {{ unitLabel }}
        </BaseButton>
      </div>
    </div>
  </BaseDialog>
</template>
