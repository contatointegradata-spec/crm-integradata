/** Textos da prospecção por nicho (a API só conhece as chaves). */
export const ITEM_STATUS = {
  queued: { label: 'Na fila', tone: 'neutral' },
  dispatched: { label: 'Enviando', tone: 'info' },
  sent: { label: 'Enviada', tone: 'success' },
  test: { label: 'Teste enviado', tone: 'brand' },
  skipped: { label: 'Pulada', tone: 'warning' },
  failed: { label: 'Falhou', tone: 'danger' },
  cancelled: { label: 'Cancelada', tone: 'neutral' },
}

/** Ex.: { queued: 3, sent: 2 } → "3 na fila · 2 enviadas" */
export function describeCounts(counts = {}) {
  const parts = []
  if (counts.queued) parts.push(`${counts.queued} na fila`)
  if (counts.dispatched) parts.push(`${counts.dispatched} enviando`)
  if (counts.sent) parts.push(`${counts.sent} ${counts.sent === 1 ? 'enviada' : 'enviadas'}`)
  if (counts.test) parts.push(`${counts.test} ${counts.test === 1 ? 'teste' : 'testes'}`)
  if (counts.skipped) parts.push(`${counts.skipped} ${counts.skipped === 1 ? 'pulada' : 'puladas'}`)
  if (counts.failed) parts.push(`${counts.failed} com falha`)
  return parts.join(' · ') || 'Nenhuma empresa ainda'
}
