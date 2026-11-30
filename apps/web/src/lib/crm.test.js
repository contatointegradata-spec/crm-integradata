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
