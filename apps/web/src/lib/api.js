/**
 * Cliente HTTP da API.
 *
 * - Sempre envia cookies (sessão httpOnly) — front e API estão na mesma origem.
 * - Em métodos que alteram dados, envia o header X-CSRF-Token recebido no login / /auth/me.
 * - Erros da API chegam como { code, message, details } e viram ApiError.
 */

const BASE_URL = import.meta.env.VITE_API_BASE ?? '/api/v1'
const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])

let csrfToken = null
let unauthorizedHandler = null
// Conta de marketing escolhida no topo (Integradata ou um cliente de tráfego).
// Vai no header X-Marketing-Account de toda chamada /marketing.
let marketingAccount = null

export function setMarketingAccount(id) {
  marketingAccount = id || null
}

export function setCsrfToken(token) {
  csrfToken = token || null
}

/** Chamado quando a sessão expira no meio do uso (para mandar de volta ao login). */
export function onUnauthorized(handler) {
  unauthorizedHandler = handler
}

export class ApiError extends Error {
  constructor(status, code, message, details = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

/**
 * @param {string} path  caminho relativo a /api/v1, ex.: '/auth/me'
 * `rawBody` envia um arquivo (Blob/File) como está, com o Content-Type informado em `headers`.
 * @param {{ method?: string, body?: unknown, rawBody?: Blob, headers?: Record<string,string>, signal?: AbortSignal }} [options]
 */
export async function api(path, { method = 'GET', body, rawBody, headers = {}, signal } = {}) {
  const finalHeaders = { Accept: 'application/json', ...headers }
  if (body !== undefined) finalHeaders['Content-Type'] = 'application/json'
  if (!SAFE_METHODS.has(method) && csrfToken) finalHeaders['X-CSRF-Token'] = csrfToken
  if (path.startsWith('/marketing') && marketingAccount && !finalHeaders['X-Marketing-Account']) {
    finalHeaders['X-Marketing-Account'] = marketingAccount
  }

  let response
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method,
      headers: finalHeaders,
      body: rawBody ?? (body !== undefined ? JSON.stringify(body) : undefined),
      credentials: 'same-origin',
      signal,
    })
  } catch (err) {
    if (err?.name === 'AbortError') throw err
    throw new ApiError(0, 'network_error', 'Sem conexão com o servidor. Verifique sua internet.')
  }

  if (response.status === 204) return null
  const data = await response.json().catch(() => null)

  if (!response.ok) {
    const error = new ApiError(
      response.status,
      data?.code ?? 'http_error',
      data?.message ?? 'Algo deu errado. Tente novamente.',
      data?.details ?? null,
    )
    // /auth/me é usado justamente para descobrir se há sessão: não redireciona.
    if (error.code === 'not_authenticated' && path !== '/auth/me' && unauthorizedHandler) {
      unauthorizedHandler(error)
    }
    throw error
  }
  return data
}
