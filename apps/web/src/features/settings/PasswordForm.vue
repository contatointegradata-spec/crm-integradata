<script setup>
/** Troca da própria senha. As outras sessões (outros navegadores) são encerradas. */
import { useMutation } from '@tanstack/vue-query'
import { reactive } from 'vue'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import { useToast } from '@/composables/useToast'
import { changePassword } from '@/lib/crm'
import { errorMessage } from '@/lib/format'

const toast = useToast()
const form = reactive({ current: '', next: '', confirm: '' })
const mismatch = () => form.confirm && form.next !== form.confirm

const save = useMutation({
  mutationFn: () => changePassword({ current_password: form.current, new_password: form.next }),
  onSuccess: () => {
    form.current = form.next = form.confirm = ''
    toast.success('Senha alterada. As outras sessões foram encerradas.')
  },
  onError: (err) => toast.error(errorMessage(err)),
})
</script>

<template>
  <form class="max-w-sm space-y-4" @submit.prevent="!mismatch() && save.mutate()">
    <BaseInput
      v-model="form.current"
      label="Senha atual"
      type="password"
      autocomplete="current-password"
      required
    />
    <BaseInput
      v-model="form.next"
      label="Nova senha"
      type="password"
      autocomplete="new-password"
      minlength="10"
      hint="Mínimo de 10 caracteres."
      required
    />
    <BaseInput
      v-model="form.confirm"
      label="Repita a nova senha"
      type="password"
      autocomplete="new-password"
      :error="mismatch() ? 'As senhas não conferem.' : ''"
      required
    />
    <BaseButton type="submit" :loading="save.isPending.value">Trocar senha</BaseButton>
  </form>
</template>
