<script setup>
import { ChevronLeft } from 'lucide-vue-next'
import { useRouter } from 'vue-router'

import CompanyDetail from '@/features/companies/CompanyDetail.vue'

defineProps({ id: { type: String, required: true } })
const router = useRouter()
</script>

<template>
  <div class="page">
    <RouterLink
      to="/empresas"
      class="mb-4 inline-flex items-center gap-1 text-[13px] text-muted hover:text-fg"
    >
      <ChevronLeft class="size-4" aria-hidden="true" /> Empresas
    </RouterLink>
    <CompanyDetail :id="id" :key="id" @deleted="router.push('/empresas')" />
  </div>
</template>
