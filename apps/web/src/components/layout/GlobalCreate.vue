<script setup>
/** Diálogos de criação acionados de qualquer lugar (botão Novo, tecla N, paleta). */
import CompanyFormDialog from '@/features/companies/CompanyFormDialog.vue'
import ContactFormDialog from '@/features/contacts/ContactFormDialog.vue'
import TaskFormDialog from '@/features/tasks/TaskFormDialog.vue'
import { useUiStore } from '@/stores/ui'

const ui = useUiStore()
</script>

<template>
  <ContactFormDialog
    :open="ui.createType === 'contact'"
    :defaults="ui.createDefaults"
    @close="ui.closeCreate()"
  />
  <CompanyFormDialog
    :open="ui.createType === 'company'"
    :defaults="ui.createDefaults"
    @close="ui.closeCreate()"
  />
  <TaskFormDialog
    :open="ui.createType === 'task'"
    :defaults="ui.createDefaults"
    @close="ui.closeCreate()"
  />
</template>
