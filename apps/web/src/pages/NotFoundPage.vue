<script setup>
import { Compass } from 'lucide-vue-next'

import EmptyState from '@/components/ui/EmptyState.vue'
</script>

<template>
  <main class="flex min-h-dvh items-center justify-center">
    <EmptyState
      :icon="Compass"
      title="Página não encontrada"
      description="O endereço pode ter mudado ou não existe."
    >
      <RouterLink to="/" class="text-sm font-normal text-brand hover:text-brand-hover">
        Voltar para o início
      </RouterLink>
    </EmptyState>
  </main>
</template>
