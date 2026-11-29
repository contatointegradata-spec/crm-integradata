<script setup>
import { CircleAlert } from 'lucide-vue-next'
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import BaseButton from '@/components/ui/BaseButton.vue'
import BaseInput from '@/components/ui/BaseInput.vue'
import { safeRedirect } from '@/app/redirect'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const email = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')

async function submit() {
  error.value = ''
  loading.value = true
  try {
    await auth.login(email.value, password.value)
    router.replace(safeRedirect(route.query.redirect))
  } catch (err) {
    error.value = err.message ?? 'Não foi possível entrar.'
    password.value = ''
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="grid min-h-dvh lg:grid-cols-[1fr_minmax(420px,40%)]">
    <!-- Formulário -->
    <main class="flex flex-col px-6 py-10 sm:px-12">
      <div class="flex items-center gap-2.5">
        <div
          class="flex size-8 items-center justify-center rounded-lg bg-brand text-white"
          aria-hidden="true"
        >
          <svg viewBox="0 0 32 32" class="size-5">
            <circle cx="16" cy="9.5" r="2.4" fill="currentColor" />
            <rect x="13.8" y="13.5" width="4.4" height="10" rx="2.2" fill="currentColor" />
          </svg>
        </div>
        <span class="text-[15px] font-normal tracking-tightish">Integradata</span>
      </div>

      <div class="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
        <h1 class="text-[32px] font-light leading-tight tracking-display">Bem-vindo de volta</h1>
        <p class="mt-2 text-sm text-muted">Entre para acessar o CRM da Integradata.</p>

        <form class="mt-10 space-y-5" novalidate @submit.prevent="submit">
          <BaseInput
            v-model="email"
            label="E-mail"
            type="email"
            autocomplete="username"
            placeholder="voce@integradata.com.br"
            required
            autofocus
          />
          <BaseInput
            v-model="password"
            label="Senha"
            type="password"
            autocomplete="current-password"
            required
          />

          <Transition name="fade">
            <div
              v-if="error"
              role="alert"
              class="flex items-start gap-2.5 rounded-md bg-danger-soft px-3.5 py-3 text-sm text-danger-fg"
            >
              <CircleAlert class="mt-px size-4 shrink-0" aria-hidden="true" />
              {{ error }}
            </div>
          </Transition>

          <BaseButton
            type="submit"
            size="lg"
            class="w-full"
            :loading="loading"
            :disabled="!email || !password"
          >
            Entrar
          </BaseButton>
        </form>
      </div>

      <p class="text-xs text-muted">Uso interno e exclusivo da Integradata · Patos de Minas - MG</p>
    </main>

    <!-- Painel lateral decorativo -->
    <aside
      class="relative hidden overflow-hidden border-l border-border bg-surface lg:flex lg:flex-col lg:justify-end lg:p-12"
      aria-hidden="true"
    >
      <div class="absolute -right-24 -top-24 size-[420px] rounded-full bg-brand/[0.07] blur-3xl" />
      <div class="absolute -bottom-32 left-10 size-[360px] rounded-full bg-info/[0.08] blur-3xl" />
      <div class="relative">
        <p class="text-[28px] font-light leading-snug tracking-display text-fg">
          Contatos, pipeline e contratos<br />
          <span class="text-muted">em um só lugar, do primeiro contato à renovação.</span>
        </p>
        <div class="mt-8 flex flex-wrap gap-2 text-xs text-muted">
          <span class="rounded-full border border-border bg-bg px-3 py-1">Pipeline</span>
          <span class="rounded-full border border-border bg-bg px-3 py-1">Contratos e MRR</span>
          <span class="rounded-full border border-border bg-bg px-3 py-1">Captura via n8n</span>
          <span class="rounded-full border border-border bg-bg px-3 py-1"
            >Busca de leads com IA</span
          >
        </div>
      </div>
    </aside>
  </div>
</template>
