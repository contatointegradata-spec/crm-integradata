<script setup>
import { Building2, CalendarClock, FileSignature, User } from 'lucide-vue-next'
import { computed } from 'vue'

import UserAvatar from '@/components/ui/UserAvatar.vue'
import { formatBRL, formatDue, parseDateOnly } from '@/lib/format'

const props = defineProps({ opp: { type: Object, required: true } })
const emit = defineEmits(['open'])

const overdue = computed(() => {
  if (!props.opp.expected_close_date || props.opp.status !== 'open') return false
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return parseDateOnly(props.opp.expected_close_date) < today
})
const daysInStage = computed(() => {
  if (!props.opp.stage_entered_at) return null
  return Math.floor((Date.now() - new Date(props.opp.stage_entered_at)) / 86_400_000)
})
</script>

<template>
  <article
    :data-opp-id="opp.id"
    class="group cursor-grab rounded-lg border border-border bg-bg p-3 transition-[border-color,box-shadow] duration-fast hover:border-border-strong active:cursor-grabbing"
  >
    <button
      type="button"
      class="block w-full text-left text-sm font-normal text-fg focus-visible:outline-none group-focus-within:text-brand"
      :aria-label="`Abrir oportunidade ${opp.title}`"
      @click="emit('open', opp)"
    >
      {{ opp.title }}
    </button>
    <p
      v-if="opp.company || opp.contact"
      class="mt-1 flex items-center gap-1 truncate text-xs text-muted"
    >
      <component :is="opp.company ? Building2 : User" class="size-3 shrink-0" aria-hidden="true" />
      <span class="truncate">{{ opp.company?.name ?? opp.contact?.name }}</span>
    </p>
    <p v-if="opp.value || opp.mrr" class="mt-2 text-[13px] tabular-nums text-fg">
      <span v-if="opp.value">{{ formatBRL(opp.value) }}</span>
      <span v-if="opp.value && opp.mrr" class="text-subtle"> + </span>
      <span v-if="opp.mrr"
        >{{ formatBRL(opp.mrr) }}<span class="text-xs text-muted">/mês</span></span
      >
    </p>
    <div class="mt-2 flex items-center gap-2 text-[11px] text-muted">
      <span
        v-if="opp.expected_close_date"
        class="inline-flex items-center gap-1"
        :class="overdue ? 'text-danger-fg' : ''"
        :title="overdue ? 'Previsão de fechamento já passou' : 'Previsão de fechamento'"
      >
        <CalendarClock class="size-3" aria-hidden="true" />
        {{ formatDue(opp.expected_close_date) }}
      </span>
      <span
        v-if="daysInStage !== null && daysInStage > 0"
        :title="`${daysInStage} dia(s) nesta etapa`"
      >
        {{ daysInStage }}d na etapa
      </span>
      <FileSignature
        v-if="opp.contracts_count"
        class="size-3 text-success"
        aria-label="Tem contrato"
      />
      <UserAvatar
        v-if="opp.owner"
        :name="opp.owner.name"
        size="sm"
        class="ml-auto !size-5 !text-[9px]"
      />
    </div>
  </article>
</template>
