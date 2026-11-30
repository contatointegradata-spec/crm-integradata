<script setup>
import { ChevronLeft } from 'lucide-vue-next'
import { useRouter } from 'vue-router'

import ContactDetail from '@/features/contacts/ContactDetail.vue'

defineProps({ id: { type: String, required: true } })
const router = useRouter()
</script>

<template>
  <div class="page">
    <RouterLink
      to="/contatos"
      class="mb-4 inline-flex items-center gap-1 text-[13px] text-muted hover:text-fg"
    >
      <ChevronLeft class="size-4" aria-hidden="true" /> Contatos
    </RouterLink>
    <ContactDetail :id="id" :key="id" @deleted="router.push('/contatos')" />
  </div>
</template>
