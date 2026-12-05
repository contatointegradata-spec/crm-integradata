import { describe, expect, it } from 'vitest'

import { describeCounts } from './constants'

describe('describeCounts', () => {
  it('resume a fila do nicho', () => {
    expect(describeCounts({ queued: 3, sent: 1, skipped: 2 })).toBe(
      '3 na fila · 1 enviada · 2 puladas',
    )
    expect(describeCounts({})).toBe('Nenhuma empresa ainda')
  })
})
