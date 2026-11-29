import { describe, expect, it } from 'vitest'

import { safeRedirect } from './redirect'

describe('safeRedirect', () => {
  it('aceita caminhos internos', () => {
    expect(safeRedirect('/contatos?x=1')).toBe('/contatos?x=1')
  })

  it('bloqueia destinos externos ou inválidos', () => {
    for (const v of ['//evil.com', '/\\evil.com', 'https://evil.com', undefined, ['/a']]) {
      expect(safeRedirect(v)).toBe('/')
    }
  })
})
