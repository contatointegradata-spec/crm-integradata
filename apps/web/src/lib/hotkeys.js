/** Utilitários de atalhos de teclado (sequências estilo "G depois C"). */

export const SEQUENCE_TIMEOUT_MS = 1000

export function isTypingTarget(el) {
  if (!el || !(el instanceof Element)) return false
  if (el.isContentEditable) return true
  return ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName)
}

export const isMac =
  typeof navigator !== 'undefined' && /mac|iphone|ipad/i.test(navigator.userAgent ?? '')

export const modKeyLabel = isMac ? '⌘' : 'Ctrl'

/**
 * Cria um "leitor" de sequências. A cada tecla, devolve a sequência completa
 * reconhecida (ex.: "g c") ou null.
 *
 * @param {string[]} sequences  ex.: ['g c', 'g h', '?', 'n']
 * @param {number} [timeout]    tempo máximo entre as teclas da sequência
 */
export function createSequenceMatcher(sequences, timeout = SEQUENCE_TIMEOUT_MS) {
  let buffer = []
  let lastAt = 0

  const isPrefix = (joined) => sequences.some((s) => s.startsWith(`${joined} `))

  return function feed(rawKey, now = Date.now()) {
    const key = rawKey.length === 1 ? rawKey.toLowerCase() : rawKey
    if (now - lastAt > timeout) buffer = []
    lastAt = now

    buffer.push(key)
    let joined = buffer.join(' ')

    // A sequência em andamento não leva a lugar nenhum: recomeça a partir desta tecla.
    if (!sequences.includes(joined) && !isPrefix(joined)) {
      buffer = [key]
      joined = key
    }

    if (sequences.includes(joined)) {
      buffer = []
      return joined
    }
    if (!isPrefix(joined)) buffer = []
    return null
  }
}
