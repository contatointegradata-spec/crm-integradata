/**
 * Leitor de CSV (RFC 4180) sem dependências.
 * - Detecta o separador (";" do Excel em pt-BR, "," ou tab) pela primeira linha.
 * - Aceita aspas, aspas escapadas ("") e quebras de linha dentro de aspas.
 * - Remove a marca BOM do UTF-8 (caractere invisível no início).
 */

export function detectDelimiter(text) {
  const firstLine = text.split(/\r?\n/, 1)[0] ?? ''
  const counts = [';', ',', '\t'].map((d) => [d, firstLine.split(d).length - 1])
  counts.sort((a, b) => b[1] - a[1])
  return counts[0][1] > 0 ? counts[0][0] : ','
}

/** @returns {string[][]} linhas (vazias descartadas) */
export function parseCsv(input, delimiter) {
  const text = String(input ?? '').replace(/^\uFEFF/, '')
  const sep = delimiter ?? detectDelimiter(text)
  const rows = []
  let row = []
  let field = ''
  let quoted = false

  for (let i = 0; i < text.length; i++) {
    const ch = text[i]
    if (quoted) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"'
          i++
        } else {
          quoted = false
        }
      } else {
        field += ch
      }
    } else if (ch === '"' && field === '') {
      quoted = true
    } else if (ch === sep) {
      row.push(field)
      field = ''
    } else if (ch === '\n' || ch === '\r') {
      if (ch === '\r' && text[i + 1] === '\n') i++
      row.push(field)
      rows.push(row)
      row = []
      field = ''
    } else {
      field += ch
    }
  }
  if (field !== '' || row.length) {
    row.push(field)
    rows.push(row)
  }
  return rows.filter((r) => r.some((cell) => cell.trim() !== ''))
}

/** Primeira linha = cabeçalho. Devolve { headers, rows: [{cabeçalho: valor}] } */
export function parseCsvWithHeader(text) {
  const [headers = [], ...lines] = parseCsv(text)
  const clean = headers.map((h, i) => h.trim() || `Coluna ${i + 1}`)
  return {
    headers: clean,
    rows: lines.map((cells) => Object.fromEntries(clean.map((h, i) => [h, cells[i] ?? '']))),
  }
}
