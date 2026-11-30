<script setup>
import ConfirmHost from '@/components/ui/ConfirmHost.vue'
import ToastViewport from '@/components/ui/ToastViewport.vue'
</script>

<template>
  <RouterView />
  <ToastViewport />
  <ConfirmHost />
</template>
