import { describe, expect, it } from 'vitest'

import { formatBRL, monthLabel, parseBRL } from './format'

describe('dinheiro', () => {
  it('formata em reais', () => {
    expect(formatBRL('1234.5')).toBe('R$ 1.234,50')
    expect(formatBRL(0)).toBe('R$ 0,00')
    expect(formatBRL(null)).toBe('')
    expect(formatBRL(125000, { compact: true })).toMatch(/R\$ 125 mil/)
  })

  it('entende o que a pessoa digita', () => {
    expect(parseBRL('1.234,56')).toBe('1234.56')
    expect(parseBRL('R$ 1.500')).toBe('1500.00')
    expect(parseBRL('1500,5')).toBe('1500.50')
    expect(parseBRL('1234.56')).toBe('1234.56')
    expect(parseBRL('')).toBeNull()
    expect(parseBRL('abc')).toBeUndefined()
    expect(parseBRL('-5')).toBeUndefined()
  })

  it('rótulo de mês', () => {
    expect(monthLabel('2026-12')).toBe('dez/26')
  })
})
