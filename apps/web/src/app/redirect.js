/**
 * Aceita só caminhos internos no ?redirect= do login (evita "open redirect"
 * para sites externos, ex.: ?redirect=//site-malicioso.com).
 */
export function safeRedirect(value) {
  if (typeof value !== 'string') return '/'
  if (!value.startsWith('/') || value.startsWith('//') || value.startsWith('/\\')) return '/'
  return value
}
