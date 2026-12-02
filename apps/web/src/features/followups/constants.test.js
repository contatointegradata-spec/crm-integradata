import { describe, expect, it } from 'vitest'

import { delayLabel } from './constants'

describe('delayLabel', () => {
  it('formata horas e dias', () => {
    expect(delayLabel(2)).toBe('2 h')
    expect(delayLabel(24)).toBe('1 dia')
    expect(delayLabel(48)).toBe('2 dias')
    expect(delayLabel(30)).toBe('1 dia e 6 h')
  })
})
