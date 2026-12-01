<script setup>
/**
 * Ficha do contato: dados com edição inline, canais, tags, LGPD, campos personalizados,
 * timeline e tarefas. Usada na página /contatos/:id e no painel lateral da lista.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { Building2, ListPlus, MessageCircle, Trash2 } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import EntitySelect from '@/components/ui/EntitySelect.vue'
import InlineField from '@/components/ui/InlineField.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import TagBadge from '@/components/ui/TagBadge.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useRecordPatch } from '@/composables/useRecordPatch'
import { useToast } from '@/composables/useToast'
import CustomFieldValues from '@/features/custom-fields/CustomFieldValues.vue'
import ContactChannels from '@/features/contacts/ContactChannels.vue'
import TagPicker from '@/features/tags/TagPicker.vue'
import DealsPanel from '@/features/pipeline/DealsPanel.vue'
import TaskList from '@/features/tasks/TaskList.vue'
import TimelineFeed from '@/features/timeline/TimelineFeed.vue'
import { contactsApi, usersApi } from '@/lib/crm'
import {
  CONSENT_STATUS,
  CONTACT_STATUS,
  LEGAL_BASIS,
  UFS,
  formatDateTime,
  timeAgo,
  whatsappLink,
} from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const props = defineProps({
  id: { type: String, required: true },
  /** no painel lateral o cabeçalho é mais compacto */
  compact: { type: Boolean, default: false },
})
const emit = defineEmits(['deleted'])

const router = useRouter()
const toast = useToast()
const confirm = useConfirm()
const ui = useUiStore()
const qc = useQueryClient()

const query = useQuery({
  queryKey: computed(() => ['contacts', props.id]),
  queryFn: () => contactsApi.get(props.id),
})
const contact = computed(() => query.data.value)
const { data: users } = useQuery({ queryKey: ['users'], queryFn: usersApi, staleTime: 300_000 })

const { patch, errors, mutation } = useRecordPatch(contactsApi, 'contacts', () => props.id)

const tab = ref('timeline')
const editingCompany = ref(false)

const toOptions = (obj) =>
  Object.entries(obj).map(([value, v]) => ({ value, label: typeof v === 'string' ? v : v.label }))
const statusOptions = toOptions(CONTACT_STATUS)
const ufOptions = UFS.map((uf) => ({ value: uf, label: uf }))
const userOptions = computed(() => (users.value ?? []).map((u) => ({ value: u.id, label: u.name })))

const whatsapp = computed(() => contact.value?.phones.find((p) => p.is_whatsapp))

async function saveChannels({ emails, phones }) {
  return Boolean(await patch({ emails, phones }))
}

async function changeCompany(value) {
  editingCompany.value = false
  if (value === undefined) return
  await patch(
    value?.id
      ? { company_id: value.id }
      : value
        ? { company_name: value.name }
        : { company_id: null },
  )
  qc.invalidateQueries({ queryKey: ['companies'] })
}

const remove = useMutation({
  mutationFn: () => contactsApi.remove(props.id),
  onSuccess: () => {
    qc.invalidateQueries({ queryKey: ['contacts'] })
    const id = props.id
    toast.info('Contato excluído', {
      action: {
        label: 'Desfazer',
        onClick: () =>
          contactsApi.restore(id).then(() => qc.invalidateQueries({ queryKey: ['contacts'] })),
      },
    })
    emit('deleted')
  },
})

async function askDelete() {
  const ok = await confirm({
    title: 'Excluir contato?',
    message: `${contact.value.name} vai para a lixeira. Dá para desfazer logo em seguida.`,
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate()
}

function newTask() {
  ui.openCreate('task', {
    contact: { id: contact.value.id, name: contact.value.name },
    company: contact.value.company,
  })
}
</script>

<template>
  <div v-if="query.isPending.value" class="space-y-4 p-6">
    <SkeletonBlock class="h-12 w-1/2" />
    <SkeletonBlock class="h-40" />
  </div>

  <EmptyState
    v-else-if="query.isError.value"
    title="Contato não encontrado"
    description="Ele pode ter sido excluído ou mesclado com outro registro."
  >
    <BaseButton variant="secondary" size="sm" @click="router.push('/contatos')">
      Ver contatos
    </BaseButton>
  </EmptyState>

  <div v-else-if="contact" :class="compact ? 'p-5' : ''">
    <!-- Cabeçalho -->
    <header class="flex flex-wrap items-start gap-4">
      <UserAvatar :name="contact.name" size="lg" />
      <div class="min-w-0 flex-1">
        <h1 :class="compact ? 'text-xl font-light' : 'page-title'">{{ contact.name }}</h1>
        <p class="mt-1 flex flex-wrap items-center gap-x-2 text-sm text-muted">
          <span v-if="contact.job_title">{{ contact.job_title }}</span>
          <span v-if="contact.job_title && contact.company" aria-hidden="true">·</span>
          <RouterLink
            v-if="contact.company"
            :to="`/empresas/${contact.company.id}`"
            class="inline-flex items-center gap-1 hover:text-brand"
          >
            <Building2 class="size-3.5" aria-hidden="true" />{{ contact.company.name }}
          </RouterLink>
        </p>
        <div class="mt-2 flex flex-wrap items-center gap-1.5">
          <StatusBadge :tone="CONTACT_STATUS[contact.status]?.tone">
            {{ CONTACT_STATUS[contact.status]?.label }}
          </StatusBadge>
          <TagBadge
            v-for="tag in contact.tags"
            :key="tag.id"
            :tag="tag"
            removable
            @remove="
              patch({ tag_ids: contact.tags.filter((t) => t.id !== tag.id).map((t) => t.id) })
            "
          />
          <TagPicker
            :model-value="contact.tags.map((t) => t.id)"
            label="Tag"
            @update:model-value="(ids) => patch({ tag_ids: ids })"
          />
        </div>
      </div>
      <div class="flex gap-2">
        <a
          v-if="whatsapp"
          :href="whatsappLink(whatsapp.phone)"
          target="_blank"
          rel="noopener"
          class="inline-flex h-8 items-center gap-1.5 rounded-md border border-border px-3 text-[13px] font-normal text-fg transition-colors duration-fast hover:border-border-strong hover:bg-surface"
        >
          <MessageCircle class="size-4 text-success" aria-hidden="true" /> WhatsApp
        </a>
        <BaseButton variant="secondary" size="sm" @click="newTask">
          <ListPlus class="size-4" aria-hidden="true" /> Tarefa
        </BaseButton>
        <BaseButton variant="ghost" size="icon" aria-label="Excluir contato" @click="askDelete">
          <Trash2 class="size-4" aria-hidden="true" />
        </BaseButton>
      </div>
    </header>

    <div class="mt-8 grid gap-8" :class="compact ? '' : 'lg:grid-cols-[360px_1fr]'">
      <!-- Dados -->
      <section aria-label="Dados do contato" class="space-y-6">
        <div>
          <h2 class="mb-1 text-[13px] font-normal text-muted">Dados</h2>
          <InlineField
            label="Nome"
            :value="contact.name"
            :error="errors.name"
            @save="(v) => patch({ name: v })"
          />
          <InlineField
            label="Status"
            type="select"
            :options="statusOptions"
            :value="contact.status"
            @save="(v) => v && patch({ status: v })"
          />
          <InlineField
            label="Cargo"
            :value="contact.job_title"
            @save="(v) => patch({ job_title: v })"
          />
          <div class="grid grid-cols-[minmax(0,9rem)_1fr] items-start gap-3 py-1.5">
            <span class="pt-1.5 text-[13px] text-muted">Empresa</span>
            <div v-if="editingCompany" class="min-w-0">
              <EntitySelect
                :model-value="null"
                kind="company"
                allow-create
                placeholder="Buscar ou criar…"
                @update:model-value="changeCompany"
              />
              <div class="mt-1 flex gap-3 px-1 text-xs">
                <button
                  v-if="contact.company"
                  type="button"
                  class="text-danger-fg hover:underline"
                  @click="changeCompany(null)"
                >
                  Remover vínculo
                </button>
                <button
                  type="button"
                  class="text-muted hover:underline"
                  @click="editingCompany = false"
                >
                  Cancelar
                </button>
              </div>
            </div>
            <button
              v-else
              type="button"
              class="flex min-h-8 items-center rounded-md px-2 py-1 text-left text-sm hover:bg-surface-muted"
              aria-label="Alterar empresa"
              @click="editingCompany = true"
            >
              <span :class="contact.company ? 'text-fg' : 'text-subtle'">
                {{ contact.company?.name ?? 'Adicionar' }}
              </span>
            </button>
          </div>
          <InlineField label="Cidade" :value="contact.city" @save="(v) => patch({ city: v })" />
          <InlineField
            label="UF"
            type="select"
            :options="ufOptions"
            :value="contact.state"
            @save="(v) => patch({ state: v })"
          />
          <InlineField label="Origem" :value="contact.source" @save="(v) => patch({ source: v })" />
          <InlineField
            label="Responsável"
            type="select"
            :options="userOptions"
            :value="contact.owner?.id ?? null"
            @save="(v) => patch({ owner_id: v })"
          />
        </div>

        <ContactChannels
          :emails="contact.emails"
          :phones="contact.phones"
          :errors="errors"
          :saving="mutation.isPending.value"
          :save="saveChannels"
        />

        <CustomFieldValues
          entity="contact"
          :values="contact.custom_fields"
          :errors="errors"
          @save="(cf) => patch({ custom_fields: cf })"
        />

        <div>
          <h2 class="mb-1 text-[13px] font-normal text-muted">LGPD</h2>
          <InlineField
            label="Base legal"
            type="select"
            :options="toOptions(LEGAL_BASIS)"
            :value="contact.legal_basis"
            @save="(v) => patch({ legal_basis: v })"
          />
          <InlineField
            label="Consentimento"
            type="select"
            :options="toOptions(CONSENT_STATUS)"
            :value="contact.consent_status"
            @save="(v) => v && patch({ consent_status: v })"
          />
          <p v-if="contact.consent_at" class="px-2 text-xs text-muted">
            Registrado em {{ formatDateTime(contact.consent_at) }}
          </p>
        </div>

        <InlineField
          label="Observações"
          type="textarea"
          :value="contact.notes"
          @save="(v) => patch({ notes: v })"
        />

        <p class="text-xs text-subtle">
          Criado {{ timeAgo(contact.created_at) }} · atualizado {{ timeAgo(contact.updated_at) }}
          <template v-if="contact.last_activity_at">
            · última interação {{ timeAgo(contact.last_activity_at) }}
          </template>
        </p>
      </section>

      <!-- Timeline / tarefas -->
      <section aria-label="Atividades">
        <div class="mb-4 flex gap-4 border-b border-border" role="tablist">
          <button
            v-for="t in [
              ['timeline', 'Timeline'],
              ['deals', 'Negócios'],
              ['tasks', 'Tarefas'],
            ]"
            :key="t[0]"
            type="button"
            role="tab"
            :aria-selected="tab === t[0]"
            class="-mb-px border-b-2 pb-2.5 text-sm transition-colors duration-fast"
            :class="tab === t[0] ? 'border-brand text-fg' : 'border-transparent text-muted'"
            @click="tab = t[0]"
          >
            {{ t[1] }}
          </button>
        </div>
        <TimelineFeed v-if="tab === 'timeline'" :contact-id="contact.id" />
        <DealsPanel v-else-if="tab === 'deals'" :contact="contact" />
        <div v-else class="card">
          <TaskList :filters="{ contact_id: contact.id, status: 'open' }" hide-links>
            <template #empty>
              Nenhuma tarefa aberta.
              <button type="button" class="text-brand hover:underline" @click="newTask">
                Criar tarefa
              </button>
            </template>
          </TaskList>
        </div>
      </section>
    </div>
  </div>
</template>
