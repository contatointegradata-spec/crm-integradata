// Gatilhos das cadências (iguais aos do back-end, em app/modules/followups/models.py).
export const TRIGGERS = {
  'lead.qualified': 'Lead qualificado no WhatsApp',
  stage_entered: 'Oportunidade entrou numa etapa',
  remarketing_lost: 'Remarketing: oportunidade perdida há N dias',
  remarketing_silent: 'Remarketing: sem conversa há N dias',
}

export const RUN_STATUS = {
  active: { label: 'Agendado', tone: 'info' },
  waiting: { label: 'Enviando (n8n)', tone: 'warning' },
  done: { label: 'Concluído', tone: 'success' },
  stopped: { label: 'Parado', tone: 'neutral' },
}

export const WEEKDAYS = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']

/** "2 h", "2 dias", "1 dia e 6 h" */
export function delayLabel(hours) {
  const h = Number(hours) || 0
  if (h < 24) return `${h} h`
  const days = Math.floor(h / 24)
  const rest = h % 24
  const d = `${days} ${days === 1 ? 'dia' : 'dias'}`
  return rest ? `${d} e ${rest} h` : d
}
