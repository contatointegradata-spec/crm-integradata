import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError, api, onUnauthorized, setCsrfToken } from './api'

function mockFetch(status, body) {
  const fn = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: () =>
      body === undefined ? Promise.reject(new Error('sem corpo')) : Promise.resolve(body),
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

beforeEach(() => setCsrfToken('csrf-123'))
afterEach(() => {
  vi.unstubAllGlobals()
  onUnauthorized(null)
})

describe('api', () => {
  it('GET não envia CSRF e manda cookies', async () => {
    const fetch = mockFetch(200, { ok: true })
    await expect(api('/auth/me')).resolves.toEqual({ ok: true })
    const [url, init] = fetch.mock.calls[0]
    expect(url).toBe('/api/v1/auth/me')
    expect(init.credentials).toBe('same-origin')
    expect(init.headers['X-CSRF-Token']).toBeUndefined()
  })

  it('POST envia CSRF e JSON', async () => {
    const fetch = mockFetch(200, {})
    await api('/x', { method: 'POST', body: { a: 1 } })
    const [, init] = fetch.mock.calls[0]
    expect(init.headers['X-CSRF-Token']).toBe('csrf-123')
    expect(init.headers['Content-Type']).toBe('application/json')
    expect(init.body).toBe('{"a":1}')
  })

  it('204 devolve null', async () => {
    mockFetch(204)
    await expect(api('/auth/logout', { method: 'POST' })).resolves.toBeNull()
  })

  it('erro vira ApiError com code/message/details', async () => {
    mockFetch(422, { code: 'validation_error', message: 'Dados inválidos.', details: [1] })
    const err = await api('/x', { method: 'POST' }).catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({
      status: 422,
      code: 'validation_error',
      message: 'Dados inválidos.',
      details: [1],
    })
  })

  it('erro de rede vira network_error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api('/x')).rejects.toMatchObject({ status: 0, code: 'network_error' })
  })

  it('sessão expirada chama o handler, exceto em /auth/me', async () => {
    const handler = vi.fn()
    onUnauthorized(handler)
    mockFetch(401, { code: 'not_authenticated', message: 'Faça login' })
    await api('/contacts').catch(() => {})
    expect(handler).toHaveBeenCalledTimes(1)
    await api('/auth/me').catch(() => {})
    expect(handler).toHaveBeenCalledTimes(1)
  })
})
