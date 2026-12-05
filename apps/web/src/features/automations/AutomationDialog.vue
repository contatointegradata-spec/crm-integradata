<script setup>
/** Montar uma automação: Quando (gatilho) → Se (condições, todas) → Então (ações, em ordem). */
import { useMutation, useQuery } from '@tanstack/vue-query'
import { ArrowDown, ArrowUp, Plus, X } from 'lucide-vue-next'
import { computed, reactive, watch } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseCheckbox from '@/components/ui/BaseCheckbox.vue'
import BaseDialog from '@/components/ui/BaseDialog.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import BaseSelect from '@/components/ui/BaseSelect.vue'
import { useToast } from '@/composables/useToast'
import { ACTIONS, OPS, VALUELESS } from '@/features/automations/constants'
import { automationsApi, prospectingApi } from '@/lib/crm'
import { errorMessage, TASK_KIND, TASK_PRIORITY, toOptions } from '@/lib/format'

const props = defineProps({
  open: { type: Boolean, default: false },
  automation: { type: Object, default: null },
  triggers: { type: Array, default: () => [] },
  stages: { type: Array, default: () => [] }, // [{ id, name, pipelineName }]
  users: { type: Array, default: () => [] },
})
const emit = defineEmits(['close', 'saved'])
const toast = useToast()
const TEMPLATE_HINT =
  'Use {{contact.name}}, {{title}}, {{stage.name}}... para inserir dados do evento.'

const state = reactive({ name: '', trigger: '', conditions: [], actions: [], is_active: true })
function reset() {
  const a = props.automation
  Object.assign(state, {
    name: a?.name ?? '',
    trigger: a?.trigger ?? props.triggers[0]?.key ?? '',
    conditions: structuredClone(a?.conditions ?? []),
    actions: structuredClone(
      a?.actions ?? [{ type: 'create_task', params: { title: '', due_days: 0 } }],
    ),
    is_active: a?.is_active ?? true,
  })
}
watch(
  () => props.open,
  (o) => o && reset(),
  { immediate: true },
)

const triggerOptions = computed(() => props.triggers.map((t) => ({ value: t.key, label: t.label })))
const fieldOptions = computed(
  () =>
    props.triggers
      .find((t) => t.key === state.trigger)
      ?.fields.map((f) => ({ value: f.path, label: f.label })) ?? [],
)
const opOptions = toOptions(OPS)
const actionOptions = toOptions(ACTIONS)
const stageOptions = computed(() =>
  props.stages.map((s) => ({ value: s.id, label: `${s.pipelineName} › ${s.name}` })),
)
const userOptions = computed(() => props.users.map((u) => ({ value: u.id, label: u.name })))
// Nichos da prospecção (ação "Prospectar no WhatsApp").
const niches = useQuery({ queryKey: ['prospecting', 'niches'], queryFn: prospectingApi.niches })
const nicheOptions = computed(() =>
  (niches.data.value ?? []).map((n) => ({ value: n.id, label: n.name })),
)

function addCondition() {
  state.conditions.push({ field: fieldOptions.value[0]?.value ?? '', op: 'equals', value: '' })
}
function addAction() {
  state.actions.push({ type: 'create_task', params: { title: '', due_days: 0 } })
}
function move(list, i, delta) {
  const [item] = list.splice(i, 1)
  list.splice(i + delta, 0, item)
}
function onActionType(action) {
  action.params = action.type === 'create_task' ? { title: '', due_days: 0 } : {}
}

const save = useMutation({
  mutationFn: () => {
    const body = {
      name: state.name,
      trigger: state.trigger,
      is_active: state.is_active,
      conditions: state.conditions.map((c) => ({
        field: c.field,
        op: c.op,
        value: VALUELESS.includes(c.op) ? null : c.value,
      })),
      actions: state.actions,
    }
    return props.automation
      ? automationsApi.update(props.automation.id, body)
      : automationsApi.create(body)
  },
  onSuccess: (saved) => emit('saved', saved),
  onError: (err) => toast.error(errorMessage(err)),
})
</script>

<template>
  <BaseDialog
    :open="open"
    :title="automation ? 'Editar automação' : 'Nova automação'"
    width="max-w-3xl"
    @close="emit('close')"
  >
    <form class="space-y-6" @submit.prevent="save.mutate()">
      <BaseInput
        v-model="state.name"
        label="Nome"
        placeholder="Ex.: Preparar proposta quando marcar reunião"
        maxlength="100"
        required
      />

      <fieldset class="space-y-2">
        <legend class="mb-2 text-sm font-medium">Quando</legend>
        <BaseSelect
          v-model="state.trigger"
          aria-label="Gatilho"
          :options="triggerOptions"
          required
          @update:model-value="state.conditions = []"
        />
      </fieldset>

      <fieldset class="space-y-2">
        <legend class="mb-2 text-sm font-medium">
          Se <span class="font-normal text-muted">(todas as condições; vazio = sempre)</span>
        </legend>
        <div
          v-for="(c, i) in state.conditions"
          :key="i"
          class="grid items-end gap-2 sm:grid-cols-[1fr_150px_1fr_auto]"
        >
          <BaseSelect v-model="c.field" aria-label="Campo" :options="fieldOptions" />
          <BaseSelect v-model="c.op" aria-label="Comparação" :options="opOptions" />
          <BaseInput
            v-model="c.value"
            aria-label="Valor"
            :disabled="VALUELESS.includes(c.op)"
            placeholder="Valor"
          />
          <button
            type="button"
            class="mb-1 rounded-md p-2 text-muted hover:bg-surface-muted hover:text-fg"
            aria-label="Remover condição"
            @click="state.conditions.splice(i, 1)"
          >
            <X class="size-4" aria-hidden="true" />
          </button>
        </div>
        <BaseButton type="button" size="sm" variant="ghost" @click="addCondition">
          <Plus class="size-4" aria-hidden="true" />
          Condição
        </BaseButton>
      </fieldset>

      <fieldset class="space-y-3">
        <legend class="mb-2 text-sm font-medium">Então</legend>
        <div
          v-for="(a, i) in state.actions"
          :key="i"
          class="space-y-3 rounded-lg border border-border p-3"
        >
          <div class="flex items-end gap-2">
            <BaseSelect
              v-model="a.type"
              class="flex-1"
              :aria-label="`Ação ${i + 1}`"
              :options="actionOptions"
              @update:model-value="onActionType(a)"
            />
            <button
              type="button"
              class="mb-1 rounded-md p-2 text-muted hover:bg-surface-muted disabled:opacity-40"
              aria-label="Subir ação"
              :disabled="i === 0"
              @click="move(state.actions, i, -1)"
            >
              <ArrowUp class="size-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="mb-1 rounded-md p-2 text-muted hover:bg-surface-muted disabled:opacity-40"
              aria-label="Descer ação"
              :disabled="i === state.actions.length - 1"
              @click="move(state.actions, i, 1)"
            >
              <ArrowDown class="size-4" aria-hidden="true" />
            </button>
            <button
              type="button"
              class="mb-1 rounded-md p-2 text-muted hover:bg-surface-muted disabled:opacity-40"
              aria-label="Remover ação"
              :disabled="state.actions.length === 1"
              @click="state.actions.splice(i, 1)"
            >
              <X class="size-4" aria-hidden="true" />
            </button>
          </div>

          <template v-if="a.type === 'create_task'">
            <BaseInput v-model="a.params.title" label="Título" :hint="TEMPLATE_HINT" required />
            <div class="grid gap-3 sm:grid-cols-3">
              <BaseInput
                v-model.number="a.params.due_days"
                label="Prazo (dias)"
                type="number"
                min="0"
                max="365"
              />
              <BaseSelect
                v-model="a.params.kind"
                label="Tipo"
                :options="toOptions(TASK_KIND)"
                placeholder="Tarefa"
              />
              <BaseSelect
                v-model="a.params.priority"
                label="Prioridade"
                :options="toOptions(TASK_PRIORITY)"
                placeholder="Normal"
              />
            </div>
          </template>
          <BaseInput v-else-if="a.type === 'add_tag'" v-model="a.params.tag" label="Tag" required />
          <BaseSelect
            v-else-if="a.type === 'move_stage'"
            v-model="a.params.stage_id"
            label="Etapa de destino"
            :options="stageOptions"
            required
          />
          <BaseSelect
            v-else-if="a.type === 'assign_owner'"
            v-model="a.params.user_id"
            label="Responsável"
            :options="userOptions"
            required
          />
          <BaseInput
            v-else-if="a.type === 'call_webhook'"
            v-model="a.params.url"
            label="URL"
            type="url"
            placeholder="https://n8n.seudominio.com/webhook/..."
            hint="Recebe um POST JSON com o evento e os dados."
            required
          />
          <BaseSelect
            v-else-if="a.type === 'prospect_whatsapp'"
            v-model="a.params.niche_id"
            label="Nicho"
            :options="nicheOptions"
            hint="Use com o gatilho “Tag adicionada à empresa”. A empresa entra na fila do nicho."
            required
          />
        </div>
        <BaseButton type="button" size="sm" variant="ghost" @click="addAction">
          <Plus class="size-4" aria-hidden="true" />
          Ação
        </BaseButton>
      </fieldset>

      <div class="flex items-center justify-between gap-2 border-t border-border pt-4">
        <BaseCheckbox v-model="state.is_active" label="Ativa" />
        <div class="flex gap-2">
          <BaseButton type="button" variant="ghost" @click="emit('close')">Cancelar</BaseButton>
          <BaseButton type="submit" :loading="save.isPending.value">Salvar</BaseButton>
        </div>
      </div>
    </form>
  </BaseDialog>
</template>
