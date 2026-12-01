<script setup>
/** Criar ou editar tarefa (se vier `task`, edita). */
import { useMutation, useQueryClient } from '@tanstack/vue-query'
import { computed, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import BaseTextarea from '@/components/ui/BaseTextarea.vue'
import EntitySelect from '@/components/ui/EntitySelect.vue'
import { useToast } from '@/composables/useToast'
import { tasksApi } from '@/lib/crm'
import {
  RECURRENCE,
  TASK_KIND,
  TASK_PRIORITY,
  errorMessage,
  fieldErrors,
  formatDue,
  toDateOnly,
} from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  task: { type: Object, default: null },
  defaults: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['close', 'saved'])

const toast = useToast()
const router = useRouter()
const qc = useQueryClient()
const errors = ref({})

const empty = () => ({
  title: '',
  kind: 'todo',
  priority: 'normal',
  due_date: toDateOnly(new Date()),
  due_time: '',
  recurrence: 'none',
  description: '',
  contact: null,
  company: null,
})
const form = reactive(empty())
const editing = computed(() => Boolean(props.task))

watch(
  () => props.open,
  (open) => {
    if (!open) return
    errors.value = {}
    const { opportunity_id: _o, contract_id: _c, ...rest } = props.defaults
    Object.assign(form, empty(), rest)
    if (props.task) {
      const t = props.task
      Object.assign(form, {
        title: t.title,
        kind: t.kind,
        priority: t.priority,
        due_date: t.due_date ?? '',
        due_time: t.due_time?.slice(0, 5) ?? '',
        recurrence: t.recurrence,
        description: t.description ?? '',
        contact: t.contact,
        company: t.company,
      })
    }
  },
)

const opts = (obj) =>
  Object.entries(obj).map(([value, v]) => ({ value, label: typeof v === 'string' ? v : v.label }))

const save = useMutation({
  mutationFn: () => {
    const body = {
      title: form.title,
      kind: form.kind,
      priority: form.priority,
      due_date: form.due_date || null,
      due_time: form.due_date && form.due_time ? form.due_time : null,
      recurrence: form.recurrence,
      description: form.description,
      contact_id: form.contact?.id ?? null,
      company_id: form.company?.id ?? null,
      // vínculos extras vindos de quem abriu o diálogo (oportunidade/contrato)
      ...(editing.value
        ? {}
        : {
            opportunity_id: props.defaults.opportunity_id ?? null,
            contract_id: props.defaults.contract_id ?? null,
          }),
    }
    return editing.value ? tasksApi.update(props.task.id, body) : tasksApi.create(body)
  },
  onSuccess: (task) => {
    qc.invalidateQueries({ queryKey: ['tasks'] })
    qc.invalidateQueries({ queryKey: ['today'] })
    if (editing.value) {
      toast.success('Tarefa atualizada')
    } else {
      // Diz onde a tarefa ficou: na aba "Hoje" só aparecem as de hoje e as atrasadas.
      const today = toDateOnly(new Date())
      const in7 = toDateOnly(new Date(Date.now() + 7 * 86_400_000))
      const tab = !task.due_date
        ? 'no_date'
        : task.due_date <= today
          ? 'today'
          : task.due_date <= in7
            ? 'week'
            : 'open'
      const when = task.due_date ? formatDue(task.due_date, task.due_time) : 'sem prazo'
      toast.success(`Tarefa criada (${when})`, {
        action: {
          label: 'Ver',
          onClick: () => router.push({ path: '/tarefas', query: { aba: tab } }),
        },
      })
    }
    emit('saved', task)
    emit('close')
  },
  onError: (err) => {
    errors.value = fieldErrors(err)
    toast.error(errorMessage(err)) // sempre avisa: o erro pode ser de um campo sem destaque na tela
  },
})
</script>

<template>
  <BaseDialog
    :open="open"
    :title="editing ? 'Editar tarefa' : 'Nova tarefa'"
    width="max-w-xl"
    @close="emit('close')"
  >
    <form class="space-y-4" novalidate @submit.prevent="save.mutate()">
      <BaseInput
        v-model="form.title"
        label="O que precisa ser feito?"
        required
        autocomplete="off"
        :error="errors.title"
        placeholder="Ex.: Ligar para apresentar proposta"
      />
      <div class="grid gap-4 sm:grid-cols-3">
        <BaseSelect v-model="form.kind" label="Tipo" :options="opts(TASK_KIND)" />
        <BaseInput v-model="form.due_date" label="Prazo" type="date" :error="errors.due_date" />
        <BaseInput v-model="form.due_time" label="Hora (opcional)" type="time" />
        <BaseSelect v-model="form.priority" label="Prioridade" :options="opts(TASK_PRIORITY)" />
        <BaseSelect
          v-model="form.recurrence"
          label="Repetição"
          class="sm:col-span-2"
          :options="opts(RECURRENCE)"
        />
      </div>
      <div class="grid gap-4 sm:grid-cols-2">
        <EntitySelect v-model="form.contact" label="Contato" kind="contact" />
        <EntitySelect v-model="form.company" label="Empresa" kind="company" />
      </div>
      <BaseTextarea v-model="form.description" label="Detalhes" :rows="3" />
      <div class="flex justify-end gap-2 pt-1">
        <BaseButton variant="secondary" @click="emit('close')">Cancelar</BaseButton>
        <BaseButton type="submit" :loading="save.isPending.value">
          {{ editing ? 'Salvar' : 'Criar tarefa' }}
        </BaseButton>
      </div>
    </form>
  </BaseDialog>
</template>
