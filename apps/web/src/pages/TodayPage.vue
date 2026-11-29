<script setup>
import { vAutoAnimate } from '@formkit/auto-animate/vue'
import { CalendarCheck, CircleCheck, Circle, Plus } from 'lucide-vue-next'
import { computed } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import EmptyState from '@/components/ui/EmptyState.vue'
import StatusBadge from '@/components/ui/StatusBadge.vue'
import { useAuthStore } from '@/stores/auth'
import { useUiStore } from '@/stores/ui'

const auth = useAuthStore()
const ui = useUiStore()

const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 12) return 'Bom dia'
  if (h < 18) return 'Boa tarde'
  return 'Boa noite'
})

// "domingo, 29 de novembro" -> "Domingo, 29 de novembro" (só a primeira letra)
const todayRaw = new Intl.DateTimeFormat('pt-BR', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
}).format(new Date())
const today = todayRaw.charAt(0).toUpperCase() + todayRaw.slice(1)

// Os números entram de verdade conforme cada módulo fica pronto.
const metrics = [
  { label: 'Tarefas para hoje', phase: 1 },
  { label: 'Follow-ups pendentes', phase: 1 },
  { label: 'Contratos a renovar (30 dias)', phase: 2 },
  { label: 'Leads novos (7 dias)', phase: 3 },
]

const roadmap = [
  { label: 'Fundação: login, layout e paleta de comandos', done: true },
  { label: 'Contatos, empresas, tarefas e timeline', phase: 1 },
  { label: 'Pipeline, contratos em PDF e MRR', phase: 2 },
  { label: 'Captura de leads e integração com n8n', phase: 3 },
  { label: 'MCP e busca de leads com IA', phase: 4 },
]
</script>

<template>
  <div class="page">
    <header class="mb-8">
      <p class="text-sm text-muted">{{ today }}</p>
      <h1 class="page-title mt-1">{{ greeting }}, {{ auth.firstName }}</h1>
    </header>

    <section aria-label="Resumo do dia" class="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
      <div v-for="m in metrics" :key="m.label" class="card p-4 sm:p-5">
        <p class="text-[13px] text-muted">{{ m.label }}</p>
        <p class="metric mt-3 text-subtle">—</p>
        <StatusBadge class="mt-3">Disponível na Fase {{ m.phase }}</StatusBadge>
      </div>
    </section>

    <div class="mt-6 grid gap-6 lg:grid-cols-[1fr_380px]">
      <section class="card" aria-labelledby="agenda-title">
        <header class="flex items-center justify-between border-b border-border px-5 py-4">
          <h2 id="agenda-title" class="text-[15px]">Agenda de hoje</h2>
          <span class="text-xs text-muted">Tarefas, follow-ups e renovações</span>
        </header>
        <EmptyState
          :icon="CalendarCheck"
          title="Nada para hoje, por enquanto"
          description="Quando você cadastrar tarefas e contratos, os compromissos do dia aparecem aqui."
        >
          <BaseButton variant="secondary" size="sm" @click="ui.openPalette('Nova tarefa')">
            <Plus class="size-4" aria-hidden="true" /> Criar tarefa
          </BaseButton>
        </EmptyState>
      </section>

      <section class="card" aria-labelledby="roadmap-title">
        <header class="border-b border-border px-5 py-4">
          <h2 id="roadmap-title" class="text-[15px]">Implantação do CRM</h2>
        </header>
        <ul v-auto-animate class="space-y-1 p-3">
          <li
            v-for="step in roadmap"
            :key="step.label"
            class="flex items-start gap-3 rounded-md px-2 py-2.5"
          >
            <CircleCheck
              v-if="step.done"
              class="mt-px size-[18px] shrink-0 text-success"
              aria-hidden="true"
            />
            <Circle
              v-else
              class="mt-px size-[18px] shrink-0 text-border-strong"
              aria-hidden="true"
            />
            <span
              class="flex-1 text-sm"
              :class="step.done ? 'text-muted line-through decoration-border-strong' : 'text-fg'"
            >
              {{ step.label }}
            </span>
            <StatusBadge v-if="step.done" tone="success">Pronto</StatusBadge>
            <StatusBadge v-else>Fase {{ step.phase }}</StatusBadge>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>
