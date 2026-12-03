<script setup>
/** Ficha da empresa: dados inline, contatos vinculados, timeline (inclui a dos contatos) e tarefas. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { AtSign, Globe, ListPlus, Star, Trash2, UserPlus } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import InlineField from '@/components/ui/InlineField.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import TagBadge from '@/components/ui/TagBadge.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useRecordPatch } from '@/composables/useRecordPatch'
import { useToast } from '@/composables/useToast'
import CustomFieldValues from '@/features/custom-fields/CustomFieldValues.vue'
import TagPicker from '@/features/tags/TagPicker.vue'
import DealsPanel from '@/features/pipeline/DealsPanel.vue'
import CompanyMarketingCard from '@/features/marketing/CompanyMarketingCard.vue'
import TaskList from '@/features/tasks/TaskList.vue'
import TimelineFeed from '@/features/timeline/TimelineFeed.vue'
import { companiesApi, contactsApi, usersApi } from '@/lib/crm'
import { COMPANY_SIZE, CONTACT_STATUS, UFS, formatCnpj, formatPhone, timeAgo } from '@/lib/format'
import { useUiStore } from '@/stores/ui'

const props = defineProps({
  id: { type: String, required: true },
  compact: { type: Boolean, default: false },
})
const emit = defineEmits(['deleted'])

const router = useRouter()
const toast = useToast()
const confirm = useConfirm()
const ui = useUiStore()
const qc = useQueryClient()

const query = useQuery({
  queryKey: computed(() => ['companies', props.id]),
  queryFn: () => companiesApi.get(props.id),
})
const company = computed(() => query.data.value)
const { data: users } = useQuery({ queryKey: ['users'], queryFn: usersApi, staleTime: 300_000 })
const contactsQuery = useQuery({
  queryKey: computed(() => ['contacts', 'list', { company_id: props.id }]),
  queryFn: () => contactsApi.list({ company_id: props.id, sort: 'name', limit: 100 }),
})

const { patch, errors } = useRecordPatch(companiesApi, 'companies', () => props.id)
const tab = ref('timeline')

const sizeOptions = Object.entries(COMPANY_SIZE).map(([value, label]) => ({ value, label }))
const ufOptions = UFS.map((uf) => ({ value: uf, label: uf }))
const userOptions = computed(() => (users.value ?? []).map((u) => ({ value: u.id, label: u.name })))

const remove = useMutation({
  mutationFn: () => companiesApi.remove(props.id),
  onSuccess: () => {
    qc.invalidateQueries({ queryKey: ['companies'] })
    const id = props.id
    toast.info('Empresa excluída', {
      action: {
        label: 'Desfazer',
        onClick: () =>
          companiesApi.restore(id).then(() => qc.invalidateQueries({ queryKey: ['companies'] })),
      },
    })
    emit('deleted')
  },
})

async function askDelete() {
  const ok = await confirm({
    title: 'Excluir empresa?',
    message: `${company.value.name} vai para a lixeira. Os contatos continuam cadastrados.`,
    confirmLabel: 'Excluir',
    danger: true,
  })
  if (ok) remove.mutate()
}

const asRef = () => ({ id: company.value.id, name: company.value.name })
</script>

<template>
  <div v-if="query.isPending.value" class="space-y-4 p-6">
    <SkeletonBlock class="h-12 w-1/2" />
    <SkeletonBlock class="h-40" />
  </div>

  <EmptyState
    v-else-if="query.isError.value"
    title="Empresa não encontrada"
    description="Ela pode ter sido excluída ou mesclada com outro registro."
  >
    <BaseButton variant="secondary" size="sm" @click="router.push('/empresas')">
      Ver empresas
    </BaseButton>
  </EmptyState>

  <div v-else-if="company" :class="compact ? 'p-5' : ''">
    <header class="flex flex-wrap items-start gap-4">
      <UserAvatar :name="company.name" size="lg" square />
      <div class="min-w-0 flex-1">
        <h1 :class="compact ? 'text-xl font-light' : 'page-title'">{{ company.name }}</h1>
        <p class="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
          <span v-if="company.segment">{{ company.segment }}</span>
          <span v-if="company.city"
            >{{ company.city }}{{ company.state ? ` - ${company.state}` : '' }}</span
          >
          <a
            v-if="company.website"
            :href="company.website"
            target="_blank"
            rel="noopener"
            class="inline-flex items-center gap-1 hover:text-brand"
          >
            <Globe class="size-3.5" aria-hidden="true" />Site
          </a>
          <a
            v-if="company.instagram"
            :href="`https://instagram.com/${company.instagram}`"
            target="_blank"
            rel="noopener"
            class="inline-flex items-center gap-1 hover:text-brand"
          >
            <AtSign class="size-3.5" aria-hidden="true" />{{ company.instagram }}
          </a>
          <span v-if="company.rating" class="inline-flex items-center gap-1">
            <Star class="size-3.5 text-warning" aria-hidden="true" />
            {{ company.rating.toFixed(1) }}
            <span v-if="company.reviews_count">({{ company.reviews_count }})</span>
          </span>
        </p>
        <div class="mt-2 flex flex-wrap items-center gap-1.5">
          <TagBadge
            v-for="tag in company.tags"
            :key="tag.id"
            :tag="tag"
            removable
            @remove="
              patch({ tag_ids: company.tags.filter((t) => t.id !== tag.id).map((t) => t.id) })
            "
          />
          <TagPicker
            :model-value="company.tags.map((t) => t.id)"
            label="Tag"
            @update:model-value="(ids) => patch({ tag_ids: ids })"
          />
        </div>
      </div>
      <div class="flex gap-2">
        <BaseButton
          variant="secondary"
          size="sm"
          @click="ui.openCreate('contact', { company: asRef() })"
        >
          <UserPlus class="size-4" aria-hidden="true" /> Contato
        </BaseButton>
        <BaseButton
          variant="secondary"
          size="sm"
          @click="ui.openCreate('task', { company: asRef() })"
        >
          <ListPlus class="size-4" aria-hidden="true" /> Tarefa
        </BaseButton>
        <BaseButton variant="ghost" size="icon" aria-label="Excluir empresa" @click="askDelete">
          <Trash2 class="size-4" aria-hidden="true" />
        </BaseButton>
      </div>
    </header>

    <div class="mt-8 grid gap-8" :class="compact ? '' : 'lg:grid-cols-[380px_1fr]'">
      <section aria-label="Dados da empresa" class="space-y-6">
        <div>
          <h2 class="mb-1 text-[13px] font-normal text-muted">Dados</h2>
          <InlineField
            label="Nome"
            :value="company.name"
            :error="errors.name"
            @save="(v) => patch({ name: v })"
          />
          <InlineField
            label="Razão social"
            :value="company.legal_name"
            @save="(v) => patch({ legal_name: v })"
          />
          <InlineField
            label="CNPJ"
            :value="company.cnpj ? formatCnpj(company.cnpj) : null"
            :error="errors.cnpj"
            @save="(v) => patch({ cnpj: v })"
          />
          <InlineField
            label="Segmento"
            :value="company.segment"
            @save="(v) => patch({ segment: v })"
          />
          <InlineField
            label="Porte"
            type="select"
            :options="sizeOptions"
            :value="company.size"
            @save="(v) => patch({ size: v })"
          />
          <InlineField
            label="Telefone"
            type="tel"
            :value="company.phone ? formatPhone(company.phone) : null"
            :error="errors.phone"
            @save="(v) => patch({ phone: v })"
          />
          <InlineField
            label="E-mail"
            type="email"
            :value="company.email"
            :error="errors.email"
            @save="(v) => patch({ email: v })"
          />
          <InlineField
            label="Site"
            :value="company.website"
            :error="errors.website"
            @save="(v) => patch({ website: v })"
          />
          <InlineField
            label="Instagram"
            :value="company.instagram"
            :error="errors.instagram"
            @save="(v) => patch({ instagram: v })"
          />
          <InlineField
            label="Endereço"
            :value="company.address"
            @save="(v) => patch({ address: v })"
          />
          <InlineField label="Cidade" :value="company.city" @save="(v) => patch({ city: v })" />
          <InlineField
            label="UF"
            type="select"
            :options="ufOptions"
            :value="company.state"
            @save="(v) => patch({ state: v })"
          />
          <InlineField
            label="CEP"
            :value="company.zip_code"
            :error="errors.zip_code"
            @save="(v) => patch({ zip_code: v })"
          />
          <InlineField label="Origem" :value="company.source" @save="(v) => patch({ source: v })" />
          <InlineField
            label="Responsável"
            type="select"
            :options="userOptions"
            :value="company.owner?.id ?? null"
            @save="(v) => patch({ owner_id: v })"
          />
        </div>
        <CustomFieldValues
          entity="company"
          :values="company.custom_fields"
          :errors="errors"
          @save="(cf) => patch({ custom_fields: cf })"
        />
        <InlineField
          label="Observações"
          type="textarea"
          :value="company.notes"
          @save="(v) => patch({ notes: v })"
        />
        <CompanyMarketingCard :company-id="company.id" />
        <p class="text-xs text-subtle">
          Criada {{ timeAgo(company.created_at) }} · atualizada {{ timeAgo(company.updated_at) }}
        </p>
      </section>

      <section aria-label="Atividades">
        <div class="mb-4 flex gap-4 border-b border-border" role="tablist">
          <button
            v-for="t in [
              ['timeline', 'Timeline'],
              ['contacts', `Contatos (${company.contacts_count})`],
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
        <TimelineFeed v-if="tab === 'timeline'" :company-id="company.id" />
        <DealsPanel v-else-if="tab === 'deals'" :company="company" />
        <div v-else-if="tab === 'contacts'" class="card divide-y divide-border">
          <RouterLink
            v-for="c in contactsQuery.data.value?.items ?? []"
            :key="c.id"
            :to="`/contatos/${c.id}`"
            class="flex items-center gap-3 px-4 py-3 transition-colors duration-fast hover:bg-surface"
          >
            <UserAvatar :name="c.name" size="sm" />
            <span class="min-w-0 flex-1">
              <span class="block truncate text-sm">{{ c.name }}</span>
              <span class="block truncate text-xs text-muted">
                {{ c.job_title || c.emails[0]?.email || '' }}
              </span>
            </span>
            <StatusBadge :tone="CONTACT_STATUS[c.status]?.tone">
              {{ CONTACT_STATUS[c.status]?.label }}
            </StatusBadge>
          </RouterLink>
          <div
            v-if="!contactsQuery.data.value?.items.length"
            class="px-4 py-8 text-center text-sm text-muted"
          >
            Nenhum contato nesta empresa.
            <button
              type="button"
              class="text-brand hover:underline"
              @click="ui.openCreate('contact', { company: asRef() })"
            >
              Adicionar contato
            </button>
          </div>
        </div>
        <div v-else class="card">
          <TaskList :filters="{ company_id: company.id, status: 'open' }" />
        </div>
      </section>
    </div>
  </div>
</template>
