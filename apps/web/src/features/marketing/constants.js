/** Textos da Meta em pt-BR (a API devolve as chaves em inglês). */
export const OBJECTIVES = {
  OUTCOME_LEADS: 'Cadastros (leads)',
  OUTCOME_TRAFFIC: 'Tráfego',
  OUTCOME_ENGAGEMENT: 'Engajamento / mensagens',
  OUTCOME_AWARENESS: 'Reconhecimento',
  OUTCOME_SALES: 'Vendas',
  OUTCOME_APP_PROMOTION: 'Promoção de app',
}

export const DELIVERY = {
  ACTIVE: { label: 'Ativa', tone: 'success' },
  PAUSED: { label: 'Pausada', tone: 'neutral' },
  CAMPAIGN_PAUSED: { label: 'Campanha pausada', tone: 'neutral' },
  ADSET_PAUSED: { label: 'Conjunto pausado', tone: 'neutral' },
  DELETED: { label: 'Excluída', tone: 'neutral' },
  ARCHIVED: { label: 'Arquivada', tone: 'neutral' },
  IN_PROCESS: { label: 'Processando', tone: 'info' },
  PENDING_REVIEW: { label: 'Em análise', tone: 'warning' },
  DISAPPROVED: { label: 'Reprovada', tone: 'danger' },
  WITH_ISSUES: { label: 'Com problemas', tone: 'danger' },
  PENDING_BILLING_INFO: { label: 'Falta pagamento', tone: 'warning' },
}

export function deliveryOf(status) {
  return DELIVERY[status] ?? { label: status ?? '—', tone: 'neutral' }
}

export const fmtInt = (n) => (n ?? 0).toLocaleString('pt-BR')
export const fmtPct = (n) => (n === null || n === undefined ? '—' : `${n.toLocaleString('pt-BR')}%`)
export const fmtRoas = (n) =>
  n === null || n === undefined ? '—' : `${Number(n).toLocaleString('pt-BR')}x`
