import { describe, expect, it } from 'vitest'

import { toQuery } from './crm'

describe('toQuery', () => {
  it('ignora vazios e repete listas', () => {
    expect(toQuery({ q: 'ana', status: ['lead', 'customer'], owner_id: '', x: null })).toBe(
      '?q=ana&status=lead&status=customer',
    )
    expect(toQuery({})).toBe('')
  })
})

describe('captureApi', () => {
  it('chama as rotas de captura com os filtros do log', async () => {
    const { vi } = await import('vitest')
    const calls = []
    vi.stubGlobal('fetch', async (url, init) => {
      calls.push([url, init.method])
      return new Response(JSON.stringify({ items: [] }), { status: 200 })
    })
    const { captureApi } = await import('./crm')
    await captureApi.events({ source_id: 'abc', status: 'error', limit: 50 })
    await captureApi.reprocess('ev1')
    expect(calls).toEqual([
      ['/api/v1/capture/events?source_id=abc&status=error&limit=50', 'GET'],
      ['/api/v1/capture/events/ev1/reprocess', 'POST'],
    ])
    vi.unstubAllGlobals()
  })
})
