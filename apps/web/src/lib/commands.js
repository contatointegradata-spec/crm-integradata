/** Busca da paleta de comandos: ignora acentos e maiúsculas, todas as palavras precisam bater. */

export function normalize(text) {
  return String(text ?? '')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .trim()
}

/**
 * @template {{ label: string, keywords?: string[], group?: string }} T
 * @param {T[]} commands
 * @param {string} query
 * @returns {T[]}
 */
export function filterCommands(commands, query) {
  const q = normalize(query)
  if (!q) return commands
  const tokens = q.split(/\s+/)

  return commands
    .map((cmd, index) => {
      const label = normalize(cmd.label)
      const haystack = `${label} ${normalize((cmd.keywords ?? []).join(' '))} ${normalize(cmd.group)}`
      if (!tokens.every((t) => haystack.includes(t))) return null
      // Prioridade: rótulo começa com a busca > alguma palavra do rótulo começa > resto.
      const score = label.startsWith(q)
        ? 0
        : label.split(/\s+/).some((w) => w.startsWith(tokens[0]))
          ? 1
          : 2
      return { cmd, score, index }
    })
    .filter(Boolean)
    .sort((a, b) => a.score - b.score || a.index - b.index)
    .map((r) => r.cmd)
}

/** Agrupa mantendo a ordem de chegada e um índice plano (para navegar com as setas). */
export function groupCommands(commands) {
  const groups = []
  const byName = new Map()
  commands.forEach((cmd, flatIndex) => {
    const name = cmd.group ?? 'Geral'
    if (!byName.has(name)) {
      const group = { name, items: [] }
      byName.set(name, group)
      groups.push(group)
    }
    byName.get(name).items.push({ cmd, flatIndex })
  })
  return groups
}
