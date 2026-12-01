/** Formatação de dados para exibição (pt-BR). Funções puras, testadas em format.test.js. */

export const CONTACT_STATUS = {
  lead: { label: 'Lead', tone: 'info' },
  prospect: { label: 'Prospect', tone: 'warning' },
  customer: { label: 'Cliente', tone: 'success' },
  former_customer: { label: 'Ex-cliente', tone: 'neutral' },
  partner: { label: 'Parceiro', tone: 'brand' },
}

export const LEGAL_BASIS = {
  consent: 'Consentimento',
  legitimate_interest: 'Legítimo interesse',
  contract: 'Execução de contrato',
  other: 'Outra',
}

export const CONSENT_STATUS = {
  unknown: 'Não informado',
  opt_in: 'Aceitou (opt-in)',
  opt_out: 'Pediu para sair (opt-out)',
}

export const COMPANY_SIZE = {
  mei: 'MEI',
  me: 'Microempresa (ME)',
  epp: 'Pequeno porte (EPP)',
  medio: 'Médio porte',
  grande: 'Grande porte',
}

export const TASK_KIND = {
  todo: 'Tarefa',
  call: 'Ligação',
  meeting: 'Reunião',
  follow_up: 'Follow-up',
  email: 'E-mail',
  whatsapp: 'WhatsApp',
}

export const TASK_PRIORITY = {
  low: { label: 'Baixa', tone: 'neutral' },
  normal: { label: 'Normal', tone: 'neutral' },
  high: { label: 'Alta', tone: 'danger' },
}

export const RECURRENCE = {
  none: 'Não se repete',
  daily: 'Todo dia',
  weekly: 'Toda semana',
  monthly: 'Todo mês',
  yearly: 'Todo ano',
}

export const UFS =
  'AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split(' ')

/** +5534999990000 -> (34) 99999-0000 */
export function formatPhone(e164) {
  const m = /^\+55(\d{2})(\d{4,5})(\d{4})$/.exec(e164 ?? '')
  return m ? `(${m[1]}) ${m[2]}-${m[3]}` : (e164 ?? '')
}

/** Link do WhatsApp (wa.me) a partir do E.164 */
export function whatsappLink(e164) {
  return `https://wa.me/${String(e164 ?? '').replace(/\D/g, '')}`
}

/** 11222333000181 -> 11.222.333/0001-81 (também alfanumérico) */
export function formatCnpj(cnpj) {
  const c = String(cnpj ?? '')
  if (c.length !== 14) return c
  return `${c.slice(0, 2)}.${c.slice(2, 5)}.${c.slice(5, 8)}/${c.slice(8, 12)}-${c.slice(12)}`
}

export function initials(name) {
  const parts = String(name ?? '')
    .replace(/^(dr|dra|sr|sra)\.?\s+/i, '')
    .split(/\s+/)
    .filter(Boolean)
  if (!parts.length) return '?'
  const first = parts[0][0]
  const last = parts.length > 1 ? parts[parts.length - 1][0] : ''
  return (first + last).toUpperCase()
}

const dateFmt = new Intl.DateTimeFormat('pt-BR', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
})
const dateTimeFmt = new Intl.DateTimeFormat('pt-BR', {
  day: '2-digit',
  month: 'short',
  hour: '2-digit',
  minute: '2-digit',
})
const shortDateFmt = new Intl.DateTimeFormat('pt-BR', { day: '2-digit', month: 'short' })

/** "2026-11-30" (data sem hora) -> Date local, sem deslocar por fuso */
export function parseDateOnly(iso) {
  const [y, m, d] = String(iso).split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function toDateOnly(date) {
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const d = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${d}`
}

export function formatDate(value) {
  if (!value) return ''
  const date = /^\d{4}-\d{2}-\d{2}$/.test(value) ? parseDateOnly(value) : new Date(value)
  return dateFmt.format(date)
}

export function formatDateTime(value) {
  return value ? dateTimeFmt.format(new Date(value)).replace(' de ', ' ').replace('.', '') : ''
}

/** Prazo amigável: "Hoje", "Amanhã", "Ontem", "Seg., 7 dez." ... */
export function formatDue(dueDate, dueTime, now = new Date()) {
  if (!dueDate) return ''
  const due = parseDateOnly(dueDate)
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const diff = Math.round((due - today) / 86_400_000)
  let label
  if (diff === 0) label = 'Hoje'
  else if (diff === 1) label = 'Amanhã'
  else if (diff === -1) label = 'Ontem'
  else label = shortDateFmt.format(due).replace(' de ', ' ').replace('.', '')
  return dueTime ? `${label}, ${dueTime.slice(0, 5)}` : label
}

const rtf = new Intl.RelativeTimeFormat('pt-BR', { numeric: 'auto' })

/** "há 5 minutos", "ontem", "há 3 meses" */
export function timeAgo(value, now = new Date()) {
  if (!value) return ''
  const seconds = Math.round((new Date(value) - now) / 1000)
  const abs = Math.abs(seconds)
  if (abs < 45) return 'agora'
  const units = [
    ['year', 31_536_000],
    ['month', 2_592_000],
    ['week', 604_800],
    ['day', 86_400],
    ['hour', 3_600],
    ['minute', 60],
  ]
  for (const [unit, size] of units) {
    if (abs >= size) return rtf.format(Math.round(seconds / size), unit)
  }
  return rtf.format(Math.round(seconds / 60), 'minute')
}

/** Mensagem de erro amigável a partir de um ApiError (inclui o primeiro detalhe de validação). */
export function errorMessage(err) {
  if (!err) return ''
  if (err.code === 'validation_error' && Array.isArray(err.details) && err.details[0]?.msg) {
    return err.details[0].msg
  }
  return err.message ?? 'Algo deu errado.'
}

/** Erros de validação por campo: { 'emails.0.email': 'E-mail inválido.' } */
export function fieldErrors(err) {
  if (!err) return {}
  if (err.code === 'validation_error' && Array.isArray(err.details)) {
    return Object.fromEntries(
      err.details.map((d) => [d.loc.filter((p) => p !== 'body').join('.'), d.msg]),
    )
  }
  if (err.code === 'invalid_custom_fields' && err.details) {
    return Object.fromEntries(Object.entries(err.details).map(([k, v]) => [`cf.${k}`, v]))
  }
  return {}
}

// --- Fase 2: dinheiro, pipeline e contratos --------------------------------------------

const brlFmt = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' })
const brlCompact = new Intl.NumberFormat('pt-BR', {
  style: 'currency',
  currency: 'BRL',
  notation: 'compact',
  minimumFractionDigits: 0,
  maximumFractionDigits: 1,
})

/** "1234.5" | 1234.5 -> "R$ 1.234,50" (a API manda dinheiro como string decimal). */
export function formatBRL(value, { compact = false } = {}) {
  if (value === null || value === undefined || value === '') return ''
  const n = Number(value)
  if (Number.isNaN(n)) return ''
  return (compact && Math.abs(n) >= 10_000 ? brlCompact : brlFmt)
    .format(n)
    .replace(/[\u00a0\u202f]/g, ' ')
}

/**
 * Texto digitado -> string decimal para a API ("1.234,56" -> "1234.56"). Vazio -> null.
 * Aceita "1234", "1234,5", "1.234,56", "R$ 1.234,56" e "1234.56".
 */
export function parseBRL(text) {
  let raw = String(text ?? '')
    .replace(/[R$\s]/g, '')
    .trim()
  if (!raw) return null
  if (raw.includes(',')) raw = raw.replace(/\./g, '').replace(',', '.')
  else if (/^\d{1,3}(\.\d{3})+$/.test(raw)) raw = raw.replace(/\./g, '') // "1.500" = mil e quinhentos
  const n = Number(raw)
  return Number.isFinite(n) && n >= 0 ? n.toFixed(2) : undefined
}

export const OPP_STATUS = {
  open: { label: 'Aberta', tone: 'info' },
  won: { label: 'Ganha', tone: 'success' },
  lost: { label: 'Perdida', tone: 'danger' },
}

export const CONTRACT_STATUS = {
  draft: { label: 'Rascunho', tone: 'neutral' },
  sent: { label: 'Enviado', tone: 'info' },
  signed: { label: 'Assinado', tone: 'brand' },
  active: { label: 'Ativo', tone: 'success' },
  renewing: { label: 'Em renovação', tone: 'warning' },
  ended: { label: 'Encerrado', tone: 'neutral' },
  canceled: { label: 'Cancelado', tone: 'danger' },
}

/** Rótulo do botão que leva ao status (ex.: "Marcar como assinado"). */
export const CONTRACT_ACTION = {
  draft: 'Voltar para rascunho',
  sent: 'Marcar como enviado',
  signed: 'Marcar como assinado',
  active: 'Ativar contrato',
  renewing: 'Marcar em renovação',
  ended: 'Encerrar',
  canceled: 'Cancelar contrato',
}

export const CONTRACT_TYPE = {
  fixed_project: 'Projeto fechado',
  recurring: 'Recorrência',
  consulting: 'Consultoria',
  maintenance: 'Manutenção',
}

export const PAYMENT_METHOD = {
  pix: 'Pix',
  boleto: 'Boleto',
  transfer: 'Transferência',
  card: 'Cartão',
  other: 'Outro',
}

export const READJUSTMENT_INDEX = {
  none: 'Sem reajuste',
  ipca: 'IPCA',
  igpm: 'IGP-M',
  inpc: 'INPC',
  fixed: 'Percentual fixo',
}

const monthFmt = new Intl.DateTimeFormat('pt-BR', { month: 'short', year: '2-digit' })

/** "2026-12" -> "dez/26" */
export function monthLabel(ym) {
  const [y, m] = ym.split('-').map(Number)
  return monthFmt
    .format(new Date(y, m - 1, 1))
    .replace('. de ', '/')
    .replace(' de ', '/')
    .replace('.', '')
}

/** Opções de <select> a partir de um mapa { valor: rótulo | {label} } */
export function toOptions(map) {
  return Object.entries(map).map(([value, v]) => ({
    value,
    label: typeof v === 'string' ? v : v.label,
  }))
}
