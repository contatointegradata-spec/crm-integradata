<script setup>
/** Parcelas do contrato: marcar pago (um clique), desfazer, editar valor/vencimento, adicionar. */
import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { Check, Plus, RotateCcw, Trash2 } from 'lucide-vue-next'
import { computed, ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import MoneyInput from '@/components/ui/MoneyInput.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useConfirm } from '@/composables/useConfirm'
import { useToast } from '@/composables/useToast'
import { contractsApi } from '@/lib/crm'
import { errorMessage, formatBRL, formatDate, toDateOnly } from '@/lib/format'

const props = defineProps({ contract: { type: Object, required: true } })

const toast = useToast()
const confirm = useConfirm()
const qc = useQueryClient()

const refresh = () => {
  qc.invalidateQueries({ queryKey: ['contracts'] })
  qc.invalidateQueries({ queryKey: ['dashboard'] })
}
const onError = (err) => toast.error(errorMessage(err))

const update = useMutation({
  mutationFn: ({ id, body }) => contractsApi.updateInstallment(id, body),
  onSuccess: refresh,
  onError,
})
const remove = useMutation({
  mutationFn: (id) => contractsApi.removeInstallment(id),
  onSuccess: refresh,
  onError,
})
const generate = useMutation({
  mutationFn: (replace) => contractsApi.generateInstallments(props.contract.id, replace),
  onSuccess: (c) => {
    qc.setQueryData(['contracts', c.id], c)
    refresh()
    toast.success(`${c.installments.length} parcela(s) geradas`)
  },
  onError,
})
const add = useMutation({
  mutationFn: (body) => contractsApi.addInstallment(props.contract.id, body),
  onSuccess: (c) => {
    qc.setQueryData(['contracts', c.id], c)
    refresh()
    adding.value = false
  },
  onError,
})

const adding = ref(false)
const draft = ref({ due_date: toDateOnly(new Date()), amount: null })

const totals = computed(() => {
  const list = props.contract.installments.filter((i) => i.status !== 'canceled')
  const sum = (arr, f) => arr.reduce((s, i) => s + Number(f(i) ?? 0), 0)
  return {
    total: sum(list, (i) => i.amount),
    paid: sum(
      list.filter((i) => i.status === 'paid'),
      (i) => i.paid_amount ?? i.amount,
    ),
    overdue: sum(
      list.filter((i) => i.is_overdue),
      (i) => i.amount,
    ),
  }
})

async function regenerate() {
  const ok = await confirm({
    title: 'Refazer as parcelas?',
    message:
      'As parcelas atuais serão substituídas pelas calculadas a partir dos valores e datas do contrato.',
    confirmLabel: 'Refazer',
  })
  if (ok) generate.mutate(true)
}

function badge(inst) {
  if (inst.status === 'paid') return { tone: 'success', label: 'Paga' }
  if (inst.status === 'canceled') return { tone: 'neutral', label: 'Cancelada' }
  if (inst.is_overdue) return { tone: 'danger', label: 'Atrasada' }
  return { tone: 'info', label: 'A vencer' }
}
</script>

<template>
  <div>
    <div class="mb-3 flex flex-wrap items-center gap-x-6 gap-y-1 text-sm">
      <span class="text-muted"
        >Total <span class="tabular-nums text-fg">{{ formatBRL(totals.total) }}</span></span
      >
      <span class="text-muted"
        >Recebido
        <span class="tabular-nums text-success-fg">{{ formatBRL(totals.paid) }}</span></span
      >
      <span v-if="totals.overdue" class="text-muted">
        Atrasado <span class="tabular-nums text-danger-fg">{{ formatBRL(totals.overdue) }}</span>
      </span>
      <div class="ml-auto flex gap-2">
        <BaseButton
          v-if="!contract.installments.length"
          size="sm"
          :loading="generate.isPending.value"
          @click="generate.mutate(false)"
        >
          Gerar parcelas
        </BaseButton>
        <BaseButton v-else variant="ghost" size="sm" @click="regenerate">Refazer</BaseButton>
        <BaseButton variant="secondary" size="sm" @click="adding = !adding">
          <Plus class="size-4" aria-hidden="true" /> Parcela
        </BaseButton>
      </div>
    </div>

    <form
      v-if="adding"
      class="mb-3 flex flex-wrap items-end gap-3 rounded-lg border border-border p-3"
      @submit.prevent="add.mutate(draft)"
    >
      <BaseInput v-model="draft.due_date" type="date" label="Vencimento" />
      <MoneyInput v-model="draft.amount" label="Valor" />
      <BaseButton type="submit" size="md" :disabled="!draft.amount" :loading="add.isPending.value">
        Adicionar
      </BaseButton>
    </form>

    <div
      v-if="contract.installments.length"
      class="overflow-x-auto rounded-lg border border-border"
    >
      <table class="w-full min-w-[560px] text-sm">
        <thead class="bg-surface text-left text-xs text-muted">
          <tr>
            <th scope="col" class="px-3 py-2 font-normal">#</th>
            <th scope="col" class="px-3 py-2 font-normal">Vencimento</th>
            <th scope="col" class="px-3 py-2 font-normal">Descrição</th>
            <th scope="col" class="px-3 py-2 text-right font-normal">Valor</th>
            <th scope="col" class="px-3 py-2 font-normal">Situação</th>
            <th scope="col" class="px-3 py-2"><span class="sr-only">Ações</span></th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="inst in contract.installments"
            :key="inst.id"
            class="group border-t border-border"
            :class="inst.status === 'canceled' ? 'text-subtle' : ''"
          >
            <td class="px-3 py-2 tabular-nums text-muted">{{ inst.number }}</td>
            <td class="px-3 py-2 tabular-nums">{{ formatDate(inst.due_date) }}</td>
            <td class="px-3 py-2 text-muted">
              {{ inst.notes }}
              <span v-if="inst.paid_at" class="block text-xs"
                >pago em {{ formatDate(inst.paid_at) }}</span
              >
            </td>
            <td class="px-3 py-2 text-right tabular-nums">{{ formatBRL(inst.amount) }}</td>
            <td class="px-3 py-2">
              <StatusBadge :tone="badge(inst).tone">{{ badge(inst).label }}</StatusBadge>
            </td>
            <td class="whitespace-nowrap px-3 py-2 text-right">
              <BaseButton
                v-if="inst.status === 'pending'"
                variant="secondary"
                size="sm"
                :aria-label="`Marcar parcela ${inst.number} como paga`"
                @click="update.mutate({ id: inst.id, body: { status: 'paid' } })"
              >
                <Check class="size-3.5" aria-hidden="true" /> Pagar
              </BaseButton>
              <button
                v-else-if="inst.status === 'paid'"
                type="button"
                class="rounded-md p-1.5 text-subtle hover:bg-surface-muted hover:text-fg"
                :aria-label="`Desfazer pagamento da parcela ${inst.number}`"
                @click="update.mutate({ id: inst.id, body: { status: 'pending' } })"
              >
                <RotateCcw class="size-3.5" aria-hidden="true" />
              </button>
              <button
                v-if="inst.status !== 'paid'"
                type="button"
                class="ml-1 rounded-md p-1.5 text-subtle opacity-0 hover:bg-surface-muted hover:text-danger focus:opacity-100 group-hover:opacity-100"
                :aria-label="`Excluir parcela ${inst.number}`"
                @click="remove.mutate(inst.id)"
              >
                <Trash2 class="size-3.5" aria-hidden="true" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p
      v-else
      class="rounded-lg border border-dashed border-border-strong px-4 py-6 text-center text-sm text-muted"
    >
      Sem parcelas. Elas são geradas automaticamente ao ativar o contrato, ou agora pelo botão
      “Gerar parcelas”.
    </p>
  </div>
</template>
