// Constantes e funções puras do Estúdio de conteúdo (testadas em studio.test.js).

// 0 = segunda (igual ao Python: date.weekday()).
export const WEEKDAYS = [
  { value: 0, label: 'Seg' },
  { value: 1, label: 'Ter' },
  { value: 2, label: 'Qua' },
  { value: 3, label: 'Qui' },
  { value: 4, label: 'Sex' },
  { value: 5, label: 'Sáb' },
  { value: 6, label: 'Dom' },
]

export const FORMATS = [
  { value: 'mix', label: 'Misturar (arte única + carrossel)' },
  { value: 'card', label: 'Só arte única' },
  { value: 'carousel', label: 'Só carrossel' },
]

export const COUNTS = [3, 6, 9, 12].map((n) => ({ value: n, label: `${n} posts` }))

/** "9:00, 18:30 ; 12h" → ["09:00", "12:00", "18:30"] (sem repetir, em ordem). Inválidos saem. */
export function parseTimes(text) {
  const out = new Set()
  for (const raw of String(text ?? '').split(/[,;\s]+/)) {
    const m = raw.trim().match(/^(\d{1,2})(?:[:h](\d{2})?)?$/i)
    if (!m) continue
    const h = Number(m[1])
    const min = Number(m[2] ?? 0)
    if (h > 23 || min > 59) continue
    out.add(`${String(h).padStart(2, '0')}:${String(min).padStart(2, '0')}`)
  }
  return [...out].sort()
}

/** Uma linha por pilar → lista limpa (até 12). */
export function parseLines(text, max = 12) {
  return String(text ?? '')
    .split('\n')
    .map((l) => l.trim())
    .filter(Boolean)
    .slice(0, max)
}

/** Texto com *destaque* → partes para pintar na prévia ([{ text, accent }]). */
export function highlightParts(text) {
  return String(text ?? '')
    .split('*')
    .map((part, i) => ({ text: part, accent: i % 2 === 1 }))
    .filter((p) => p.text)
}
