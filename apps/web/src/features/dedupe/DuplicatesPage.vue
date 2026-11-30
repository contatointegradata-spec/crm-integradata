<script setup>
/** Encontrar e mesclar duplicados (contatos ou empresas, conforme a rota). */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { ChevronLeft, CopyCheck, GitMerge } from 'lucide-vue-next'
import { computed, reactive, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import SkeletonBlock from '@/components/ui/SkeletonBlock.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import UserAvatar from '@/components/ui/UserAvatar.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { companiesApi, contactsApi } from '@/lib/crm'
import { errorMessage, formatCnpj, formatPhone, timeAgo } from '@/lib/format'

const props = defineProps({
  /** contacts | companies */
  entity: { type: String, required: true },
})

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()

const isContacts = computed(() => props.entity === 'contacts')
const apiFor = computed(() => (isContacts.value ? contactsApi : companiesApi))
const basePath = computed(() => (isContacts.value ? '/contatos' : '/empresas'))

const query = useQuery({
  queryKey: computed(() => [props.entity, 'duplicates']),
  queryFn: () => apiFor.value.duplicates(),
})

const REASONS = {
  email: 'Mesmo e-mail',
  phone: 'Mesmo telefone',
  name: 'Nome parecido',
  cnpj: 'Mesmo CNPJ',
  place: 'Mesmo local no Google',
}

// Qual registro fica (por grupo). Padrão: o mais antigo (primeiro da lista).
const keep = reactive({})
const ignored = ref(new Set())
const groups = computed(() =>
  (query.data.value ?? []).filter((g) => !ignored.value.has(g.items.map((i) => i.id).join())),
)
const keyOf = (group) => group.items.map((i) => i.id).join()
const targetOf = (group) => keep[keyOf(group)] ?? group.items[0].id

const merge = useMutation({
  mutationFn: (group) =>
    apiFor.value.merge({
      target_id: targetOf(group),
      source_ids: group.items.map((i) => i.id).filter((id) => id !== targetOf(group)),
    }),
  onSuccess: (record) => {
    qc.invalidateQueries({ queryKey: [props.entity] })
    toast.success(`Mesclado em “${record.name}”.`)
  },
  onError: (err) => toast.error(errorMessage(err)),
})

async function askMerge(group) {
  const target = group.items.find((i) => i.id === targetOf(group))
  const ok = await confirm({
    title: `Mesclar ${group.items.length} registros?`,
    message: `Tudo (e-mails, telefones, tags, timeline e tarefas) vai para “${target.name}”. Campos vazios dele são preenchidos com os dos outros. Os demais vão para a lixeira.`,
    confirmLabel: 'Mesclar',
  })
  if (ok) merge.mutate(group)
}

function details(item) {
  if (isContacts.value) {
    return [
      ...item.emails.map((e) => e.email),
      ...item.phones.map((p) => formatPhone(p.phone)),
      item.company?.name,
    ].filter(Boolean)
  }
  return [
    item.cnpj && formatCnpj(item.cnpj),
    item.phone && formatPhone(item.phone),
    [item.city, item.state].filter(Boolean).join(' - '),
    item.contacts_count ? `${item.contacts_count} contato(s)` : null,
  ].filter(Boolean)
}
</script>

<template>
  <div class="page">
    <RouterLink
      :to="basePath"
      class="mb-4 inline-flex items-center gap-1 text-[13px] text-muted hover:text-fg"
    >
      <ChevronLeft class="size-4" aria-hidden="true" /> {{ isContacts ? 'Contatos' : 'Empresas' }}
    </RouterLink>
    <header class="mb-6">
      <h1 class="page-title">{{ isContacts ? 'Contatos duplicados' : 'Empresas duplicadas' }}</h1>
      <p class="mt-1 text-sm text-muted">
        {{
          isContacts
            ? 'Mesmo e-mail, mesmo telefone ou nome muito parecido.'
            : 'Mesmo CNPJ, telefone, local no Google ou nome parecido na mesma cidade.'
        }}
        Escolha qual registro fica e mescle.
      </p>
    </header>

    <div v-if="query.isPending.value" class="space-y-4">
      <SkeletonBlock v-for="i in 2" :key="i" class="h-36" />
    </div>

    <EmptyState
      v-else-if="!groups.length"
      :icon="CopyCheck"
      title="Nenhum duplicado encontrado"
      description="A base está limpa. Volte aqui depois de importar planilhas."
    />

    <ul v-else class="space-y-4">
      <li v-for="group in groups" :key="keyOf(group)" class="card p-4">
        <div class="mb-3 flex flex-wrap items-center gap-1.5">
          <StatusBadge v-for="r in group.reasons" :key="r" tone="warning">{{
            REASONS[r] ?? r
          }}</StatusBadge>
        </div>
        <fieldset>
          <legend class="sr-only">Qual registro manter</legend>
          <div class="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            <label
              v-for="item in group.items"
              :key="item.id"
              class="flex cursor-pointer gap-3 rounded-lg border p-3 transition-colors duration-fast"
              :class="
                targetOf(group) === item.id
                  ? 'border-brand bg-brand-soft/40'
                  : 'border-border hover:border-border-strong'
              "
            >
              <input
                type="radio"
                :name="keyOf(group)"
                :value="item.id"
                :checked="targetOf(group) === item.id"
                class="mt-1 accent-[rgb(var(--color-brand))]"
                @change="keep[keyOf(group)] = item.id"
              />
              <UserAvatar :name="item.name" size="sm" :square="!isContacts" />
              <span class="min-w-0 flex-1">
                <span class="block truncate text-sm">{{ item.name }}</span>
                <span
                  v-for="d in details(item)"
                  :key="d"
                  class="block truncate text-xs text-muted"
                  >{{ d }}</span
                >
                <span class="block text-[11px] text-subtle"
                  >criado {{ timeAgo(item.created_at) }}</span
                >
                <RouterLink
                  :to="`${basePath}/${item.id}`"
                  class="text-[11px] text-brand hover:underline"
                  @click.stop
                  >Ver ficha</RouterLink
                >
              </span>
              <StatusBadge v-if="targetOf(group) === item.id" tone="brand" class="self-start">
                Fica
              </StatusBadge>
            </label>
          </div>
        </fieldset>
        <div class="mt-3 flex justify-end gap-2">
          <BaseButton
            variant="ghost"
            size="sm"
            @click="ignored = new Set([...ignored, keyOf(group)])"
          >
            Não são duplicados
          </BaseButton>
          <BaseButton size="sm" :loading="merge.isPending.value" @click="askMerge(group)">
            <GitMerge class="size-4" aria-hidden="true" /> Mesclar
          </BaseButton>
        </div>
      </li>
    </ul>
  </div>
</template>
