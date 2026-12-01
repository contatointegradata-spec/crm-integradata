<script setup>
/**
 * Timeline unificada de um contato ou empresa: compositor (nota, ligação, reunião...)
 * + lista com "carregar mais" (paginação por cursor).
 */
import { vAutoAnimate } from '@formkit/auto-animate/vue'
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/vue-query'
import {
  CalendarDays,
  CircleCheck,
  History,
  Mail,
  MessageCircle,
  Phone,
  StickyNote,
  Trash2,
} from 'lucide-vue-next'
import { computed, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import { useToast } from '@/composables/useToast'
import { activitiesApi, companiesApi, contactsApi, contractsApi, opportunitiesApi } from '@/lib/crm'
import { errorMessage, formatDateTime, timeAgo } from '@/lib/format'

const props = defineProps({
  contactId: { type: String, default: null },
  companyId: { type: String, default: null },
  opportunityId: { type: String, default: null },
  contractId: { type: String, default: null },
})

const toast = useToast()
const qc = useQueryClient()

const KINDS = {
  note: { label: 'Nota', icon: StickyNote },
  call: { label: 'Ligação', icon: Phone },
  meeting: { label: 'Reunião', icon: CalendarDays },
  email: { label: 'E-mail', icon: Mail },
  whatsapp: { label: 'WhatsApp', icon: MessageCircle },
  task: { label: 'Tarefa', icon: CircleCheck },
  system: { label: 'Sistema', icon: History },
}
const MANUAL = ['note', 'call', 'meeting', 'email', 'whatsapp']

// Dono da timeline: o primeiro id informado (oportunidade, contrato, contato ou empresa)
const owner = computed(() => {
  if (props.opportunityId)
    return { key: 'opportunities', id: props.opportunityId, api: opportunitiesApi }
  if (props.contractId) return { key: 'contracts', id: props.contractId, api: contractsApi }
  if (props.contactId) return { key: 'contacts', id: props.contactId, api: contactsApi }
  return { key: 'companies', id: props.companyId, api: companiesApi }
})
const ownerKey = computed(() => [owner.value.key, owner.value.id])
const queryKey = computed(() => [...ownerKey.value, 'timeline'])

const timeline = useInfiniteQuery({
  queryKey,
  queryFn: ({ pageParam }) => owner.value.api.timeline(owner.value.id, pageParam),
  initialPageParam: null,
  getNextPageParam: (last) => last.next_cursor ?? undefined,
})
const items = computed(() => timeline.data.value?.pages.flatMap((p) => p.items) ?? [])

// --- compositor
const kind = ref('note')
const body = ref('')
const textarea = ref(null)

const create = useMutation({
  mutationFn: () =>
    activitiesApi.create({
      kind: kind.value,
      body: body.value,
      contact_id: props.contactId,
      company_id: props.contactId ? null : props.companyId,
      opportunity_id: props.opportunityId,
      contract_id: props.contractId,
    }),
  onSuccess: () => {
    body.value = ''
    qc.invalidateQueries({ queryKey: queryKey.value })
    qc.invalidateQueries({ queryKey: ownerKey.value, exact: true })
    toast.success(`${KINDS[kind.value].label} registrada`)
  },
  onError: (err) => toast.error(errorMessage(err)),
})

const remove = useMutation({
  mutationFn: (id) => activitiesApi.remove(id),
  onSuccess: () => qc.invalidateQueries({ queryKey: queryKey.value }),
  onError: (err) => toast.error(errorMessage(err)),
})

function submit() {
  if (body.value.trim()) create.mutate()
}

function onKeydown(event) {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
    event.preventDefault()
    submit()
  }
}

const placeholder = computed(
  () =>
    ({
      note: 'Escreva uma nota…',
      call: 'Como foi a ligação?',
      meeting: 'Resumo da reunião…',
      email: 'Resumo do e-mail enviado/recebido…',
      whatsapp: 'Resumo da conversa no WhatsApp…',
    })[kind.value],
)
</script>

<template>
  <div>
    <form class="rounded-lg border border-border bg-bg" @submit.prevent="submit">
      <div class="flex flex-wrap gap-1 border-b border-border px-2 pt-2" role="tablist">
        <button
          v-for="k in MANUAL"
          :key="k"
          type="button"
          role="tab"
          :aria-selected="kind === k"
          class="-mb-px flex items-center gap-1.5 border-b-2 px-2.5 pb-2 pt-1 text-[13px] transition-colors duration-fast"
          :class="
            kind === k ? 'border-brand text-fg' : 'border-transparent text-muted hover:text-fg'
          "
          @click="((kind = k), textarea?.focus())"
        >
          <component :is="KINDS[k].icon" class="size-3.5" aria-hidden="true" />
          {{ KINDS[k].label }}
        </button>
      </div>
      <textarea
        ref="textarea"
        v-model="body"
        rows="3"
        :placeholder="placeholder"
        aria-label="Registro na timeline"
        class="block w-full resize-y border-0 bg-transparent px-3.5 py-3 text-sm font-light placeholder:text-subtle focus:outline-none focus:ring-0"
        @keydown="onKeydown"
      />
      <div class="flex items-center justify-between px-3 pb-3">
        <span class="text-[11px] text-subtle">Ctrl/⌘ + Enter para salvar</span>
        <BaseButton
          type="submit"
          size="sm"
          :disabled="!body.trim()"
          :loading="create.isPending.value"
        >
          Registrar
        </BaseButton>
      </div>
    </form>

    <div v-if="timeline.isPending.value" class="mt-6 space-y-4">
      <SkeletonBlock v-for="i in 3" :key="i" class="h-14" />
    </div>

    <ol v-else v-auto-animate class="relative mt-6 space-y-1 pl-2">
      <li
        v-for="item in items"
        :key="item.id"
        class="group relative flex gap-3 rounded-md py-2 pr-2"
      >
        <span
          class="relative z-10 mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full border border-border bg-bg"
          :class="item.kind === 'system' ? 'text-subtle' : 'text-brand'"
          aria-hidden="true"
        >
          <component :is="KINDS[item.kind]?.icon ?? History" class="size-3.5" :stroke-width="1.7" />
        </span>
        <div class="min-w-0 flex-1">
          <p class="text-[13px]">
            <span class="font-normal text-fg">
              {{ item.subject || KINDS[item.kind]?.label }}
            </span>
            <span v-if="item.contact_name" class="text-muted"> · {{ item.contact_name }}</span>
          </p>
          <p v-if="item.body" class="mt-0.5 whitespace-pre-line break-words text-sm text-fg/90">
            {{ item.body }}
          </p>
          <p class="mt-0.5 text-xs text-muted">
            <time :datetime="item.occurred_at" :title="formatDateTime(item.occurred_at)">
              {{ timeAgo(item.occurred_at) }}
            </time>
            <span v-if="item.author"> · {{ item.author.name }}</span>
          </p>
        </div>
        <button
          v-if="MANUAL.includes(item.kind)"
          type="button"
          class="h-7 rounded-md p-1.5 text-subtle opacity-0 transition-opacity hover:bg-surface-muted hover:text-danger focus:opacity-100 group-hover:opacity-100"
          aria-label="Excluir registro"
          @click="remove.mutate(item.id)"
        >
          <Trash2 class="size-3.5" aria-hidden="true" />
        </button>
      </li>
      <li v-if="!items.length" class="py-8 text-center text-sm text-muted">
        Nada registrado ainda.
      </li>
    </ol>
    <div v-if="timeline.hasNextPage.value" class="mt-2 text-center">
      <BaseButton
        variant="ghost"
        size="sm"
        :loading="timeline.isFetchingNextPage.value"
        @click="timeline.fetchNextPage()"
      >
        Carregar mais
      </BaseButton>
    </div>
  </div>
</template>
