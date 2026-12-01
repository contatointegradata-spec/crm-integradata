<script setup>
import { ChevronLeft } from 'lucide-vue-next'
import { useRouter } from 'vue-router'

import OpportunityDetail from '@/features/pipeline/OpportunityDetail.vue'

defineProps({ id: { type: String, required: true } })
const router = useRouter()
</script>

<template>
  <div class="page">
    <RouterLink
      to="/pipeline"
      class="mb-4 inline-flex items-center gap-1 text-[13px] text-muted hover:text-fg"
    >
      <ChevronLeft class="size-4" aria-hidden="true" /> Pipeline
    </RouterLink>
    <OpportunityDetail :id="id" :key="id" @deleted="router.push('/pipeline')" />
  </div>
</template>
