<script setup>
import { ChevronLeft } from 'lucide-vue-next'

import ContractDetail from '@/features/contracts/ContractDetail.vue'

defineProps({ id: { type: String, required: true } })
</script>

<template>
  <div class="page">
    <RouterLink
      to="/contratos"
      class="mb-4 inline-flex items-center gap-1 text-[13px] text-muted hover:text-fg"
    >
      <ChevronLeft class="size-4" aria-hidden="true" /> Contratos
    </RouterLink>
    <ContractDetail :id="id" :key="id" />
  </div>
</template>
