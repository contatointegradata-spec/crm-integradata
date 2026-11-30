<script setup>
/** Mostra as tags de uma lista de ids (busca nomes/cores no cache de tags). */
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'

import TagBadge from '@/components/ui/TagBadge.vue'
import { tagsApi } from '@/lib/crm'

const model = defineModel({ type: Array, default: () => [] })
defineProps({ removable: { type: Boolean, default: false } })

const { data: tags } = useQuery({ queryKey: ['tags'], queryFn: () => tagsApi.list() })
const selected = computed(() => (tags.value ?? []).filter((t) => model.value.includes(t.id)))
</script>

<template>
  <TagBadge
    v-for="tag in selected"
    :key="tag.id"
    :tag="tag"
    :removable="removable"
    @remove="model = model.filter((id) => id !== tag.id)"
  />
</template>
