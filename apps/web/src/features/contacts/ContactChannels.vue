<script setup>
/** E-mails e telefones do contato: visualização com atalhos (e-mail, WhatsApp) e edição em lista. */
import { Mail, MessageCircle, Phone, Plus, Star, Trash2 } from 'lucide-vue-next'
import { ref } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import { formatPhone, whatsappLink } from '@/lib/format'

const props = defineProps({
  emails: { type: Array, default: () => [] },
  phones: { type: Array, default: () => [] },
  errors: { type: Object, default: () => ({}) },
  saving: { type: Boolean, default: false },
  /** async ({ emails, phones }) => sucesso? (o pai faz o PATCH) */
  save: { type: Function, required: true },
})

const editing = ref(false)
const draftEmails = ref([])
const draftPhones = ref([])

function start() {
  draftEmails.value = props.emails.map((e) => ({ ...e }))
  draftPhones.value = props.phones.map((p) => ({ ...p, phone: formatPhone(p.phone) }))
  if (!draftEmails.value.length) draftEmails.value.push({ email: '', is_primary: true })
  if (!draftPhones.value.length)
    draftPhones.value.push({ phone: '', is_whatsapp: true, is_primary: true })
  editing.value = true
}

function setPrimary(list, index) {
  list.forEach((item, i) => (item.is_primary = i === index))
}

async function submit() {
  const ok = await props.save({
    emails: draftEmails.value.filter((e) => e.email.trim()),
    phones: draftPhones.value.filter((p) => p.phone.trim()),
  })
  if (ok) editing.value = false
}
</script>

<template>
  <div>
    <div class="mb-2 flex items-center justify-between">
      <h3 class="text-[13px] font-normal text-muted">E-mails e telefones</h3>
      <button
        v-if="!editing"
        type="button"
        class="rounded px-1.5 text-[13px] text-brand hover:underline"
        @click="start"
      >
        Editar
      </button>
    </div>

    <ul v-if="!editing" class="space-y-1">
      <li v-for="e in emails" :key="e.email" class="flex items-center gap-2 text-sm">
        <Mail class="size-3.5 shrink-0 text-muted" aria-hidden="true" />
        <a :href="`mailto:${e.email}`" class="truncate hover:text-brand">{{ e.email }}</a>
        <Star
          v-if="e.is_primary && emails.length > 1"
          class="size-3 text-warning"
          aria-label="Principal"
        />
      </li>
      <li v-for="p in phones" :key="p.phone" class="flex items-center gap-2 text-sm">
        <Phone class="size-3.5 shrink-0 text-muted" aria-hidden="true" />
        <a :href="`tel:${p.phone}`" class="hover:text-brand">{{ formatPhone(p.phone) }}</a>
        <a
          v-if="p.is_whatsapp"
          :href="whatsappLink(p.phone)"
          target="_blank"
          rel="noopener"
          class="inline-flex items-center gap-1 rounded-full bg-success-soft px-2 py-0.5 text-[11px] text-success-fg hover:bg-success/15"
          :aria-label="`Abrir WhatsApp de ${formatPhone(p.phone)}`"
        >
          <MessageCircle class="size-3" aria-hidden="true" /> WhatsApp
        </a>
      </li>
      <li v-if="!emails.length && !phones.length" class="text-sm text-subtle">
        Nenhum e-mail ou telefone.
      </li>
    </ul>

    <div v-else class="space-y-3">
      <div v-for="(e, i) in draftEmails" :key="`e${i}`" class="flex items-center gap-2">
        <input
          v-model="e.email"
          type="email"
          placeholder="email@exemplo.com"
          :aria-label="`E-mail ${i + 1}`"
          class="h-8 min-w-0 flex-1 rounded-md border border-border px-2.5 text-sm font-light focus:border-brand focus:outline-none"
          :class="errors[`emails.${i}.email`] ? 'border-danger' : ''"
        />
        <button
          type="button"
          class="rounded p-1"
          :class="e.is_primary ? 'text-warning' : 'text-subtle hover:text-fg'"
          :aria-label="`Tornar principal: e-mail ${i + 1}`"
          :aria-pressed="e.is_primary"
          @click="setPrimary(draftEmails, i)"
        >
          <Star class="size-3.5" aria-hidden="true" />
        </button>
        <button
          type="button"
          class="rounded p-1 text-subtle hover:text-danger"
          :aria-label="`Remover e-mail ${i + 1}`"
          @click="draftEmails.splice(i, 1)"
        >
          <Trash2 class="size-3.5" aria-hidden="true" />
        </button>
      </div>
      <button
        type="button"
        class="flex items-center gap-1 text-[13px] text-brand"
        @click="draftEmails.push({ email: '', is_primary: !draftEmails.length })"
      >
        <Plus class="size-3.5" aria-hidden="true" /> E-mail
      </button>

      <div v-for="(p, i) in draftPhones" :key="`p${i}`" class="flex items-center gap-2">
        <input
          v-model="p.phone"
          type="tel"
          placeholder="(34) 99999-0000"
          :aria-label="`Telefone ${i + 1}`"
          class="h-8 min-w-0 flex-1 rounded-md border border-border px-2.5 text-sm font-light focus:border-brand focus:outline-none"
          :class="errors[`phones.${i}.phone`] ? 'border-danger' : ''"
        />
        <label class="flex items-center gap-1 text-xs text-muted">
          <input v-model="p.is_whatsapp" type="checkbox" class="accent-[rgb(var(--color-brand))]" />
          WhatsApp
        </label>
        <button
          type="button"
          class="rounded p-1"
          :class="p.is_primary ? 'text-warning' : 'text-subtle hover:text-fg'"
          :aria-label="`Tornar principal: telefone ${i + 1}`"
          :aria-pressed="p.is_primary"
          @click="setPrimary(draftPhones, i)"
        >
          <Star class="size-3.5" aria-hidden="true" />
        </button>
        <button
          type="button"
          class="rounded p-1 text-subtle hover:text-danger"
          :aria-label="`Remover telefone ${i + 1}`"
          @click="draftPhones.splice(i, 1)"
        >
          <Trash2 class="size-3.5" aria-hidden="true" />
        </button>
      </div>
      <button
        type="button"
        class="flex items-center gap-1 text-[13px] text-brand"
        @click="draftPhones.push({ phone: '', is_whatsapp: true, is_primary: !draftPhones.length })"
      >
        <Plus class="size-3.5" aria-hidden="true" /> Telefone
      </button>
      <p
        v-for="(msg, key) in errors"
        v-show="key.startsWith('emails') || key.startsWith('phones')"
        :key="key"
        class="text-xs text-danger-fg"
      >
        {{ msg }}
      </p>
      <div class="flex gap-2">
        <BaseButton size="sm" :loading="saving" @click="submit">Salvar</BaseButton>
        <BaseButton size="sm" variant="ghost" @click="editing = false">Cancelar</BaseButton>
      </div>
    </div>
  </div>
</template>
