/**
 * Markdown mínimo para a Documentação do CRM (sem dependência externa).
 *
 * Suporta: ## e ### títulos, parágrafos, listas (- e 1.), tabelas com |, blocos de código ```,
 * citações/avisos (> ), linha horizontal (---) e, dentro do texto, `código`, **negrito**,
 * *itálico* e [links](url). Todo o texto é escapado antes, então nada de HTML "cru" passa.
 * O conteúdo é nosso (arquivos .md do próprio front), mas escapar evita surpresas.
 */

const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
export const escapeHtml = (s) => s.replace(/[&<>"']/g, (c) => ESCAPES[c])

/** Transforma um título em âncora: "Lead Ads → CRM" → "lead-ads-crm". */
export function slugify(text) {
  return text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

function safeUrl(url) {
  // Só links http(s), âncoras e caminhos internos. Bloqueia javascript: e afins.
  return /^(https?:\/\/|\/|#|mailto:)/i.test(url) ? url : '#'
}

export function inline(text) {
  // Código primeiro (o que está dentro dele não recebe negrito/links).
  const parts = escapeHtml(text).split(/(`[^`]+`)/g)
  return parts
    .map((part) => {
      if (part.startsWith('`') && part.endsWith('`') && part.length > 1) {
        return `<code>${part.slice(1, -1)}</code>`
      }
      return part
        .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
        .replace(/(^|[\s(])\*([^*\s][^*]*)\*/g, '$1<em>$2</em>')
        .replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, url) => {
          const href = safeUrl(url.replace(/&amp;/g, '&'))
          const external = /^https?:/i.test(href)
          return `<a href="${escapeHtml(href)}"${
            external ? ' target="_blank" rel="noopener noreferrer"' : ''
          }>${label}</a>`
        })
    })
    .join('')
}

function table(lines) {
  const cells = (line) =>
    line
      .trim()
      .replace(/^\||\|$/g, '')
      .split('|')
      .map((c) => c.trim())
  const [head, , ...rows] = lines
  const th = cells(head)
    .map((c) => `<th>${inline(c)}</th>`)
    .join('')
  const tr = rows
    .map(
      (r) =>
        `<tr>${cells(r)
          .map((c) => `<td>${inline(c)}</td>`)
          .join('')}</tr>`,
    )
    .join('')
  return `<div class="doc-table"><table><thead><tr>${th}</tr></thead><tbody>${tr}</tbody></table></div>`
}

/**
 * Converte o markdown em HTML e devolve também os títulos (para o índice "Nesta seção").
 * @returns {{ html: string, headings: {id: string, text: string, level: number}[] }}
 */
export function renderMarkdown(source) {
  const lines = source.replace(/\r\n/g, '\n').split('\n')
  const out = []
  const headings = []
  let i = 0
  while (i < lines.length) {
    const line = lines[i]
    if (!line.trim()) {
      i++
      continue
    }
    if (line.startsWith('```')) {
      const code = []
      i++
      while (i < lines.length && !lines[i].startsWith('```')) code.push(lines[i++])
      i++
      out.push(`<pre><code>${escapeHtml(code.join('\n'))}</code></pre>`)
      continue
    }
    const h = /^(#{2,3})\s+(.*)$/.exec(line)
    if (h) {
      const level = h[1].length
      const id = slugify(h[2])
      headings.push({ id, text: h[2].replace(/`/g, ''), level })
      out.push(`<h${level} id="${id}">${inline(h[2])}</h${level}>`)
      i++
      continue
    }
    if (/^---+$/.test(line.trim())) {
      out.push('<hr />')
      i++
      continue
    }
    if (line.startsWith('|') && lines[i + 1] && /^\|?\s*:?-+/.test(lines[i + 1])) {
      const block = []
      while (i < lines.length && lines[i].startsWith('|')) block.push(lines[i++])
      out.push(table(block))
      continue
    }
    if (line.startsWith('>')) {
      const block = []
      while (i < lines.length && lines[i].startsWith('>')) {
        block.push(lines[i++].replace(/^>\s?/, ''))
      }
      out.push(`<blockquote>${block.map(inline).join('<br />')}</blockquote>`)
      continue
    }
    const list = /^(\s*)(-|\d+\.)\s+/.exec(line)
    if (list) {
      const ordered = list[2] !== '-'
      const items = []
      while (i < lines.length && /^(\s*)(-|\d+\.)\s+/.test(lines[i])) {
        let item = lines[i++].replace(/^(\s*)(-|\d+\.)\s+/, '')
        // Continuação da linha (indentada, sem marcador).
        while (
          i < lines.length &&
          /^\s{2,}\S/.test(lines[i]) &&
          !/^\s*(-|\d+\.)\s/.test(lines[i])
        ) {
          item += ` ${lines[i++].trim()}`
        }
        items.push(`<li>${inline(item)}</li>`)
      }
      const tag = ordered ? 'ol' : 'ul'
      out.push(`<${tag}>${items.join('')}</${tag}>`)
      continue
    }
    const para = [line]
    i++
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^(#{2,3}\s|```|>|\||---+$|\s*(-|\d+\.)\s)/.test(lines[i])
    ) {
      para.push(lines[i++])
    }
    out.push(`<p>${inline(para.join(' '))}</p>`)
  }
  return { html: out.join('\n'), headings }
}
