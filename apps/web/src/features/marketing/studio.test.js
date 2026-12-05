import { describe, expect, it } from 'vitest'

import { highlightParts, parseLines, parseTimes } from './studio'

describe('studio', () => {
  it('normaliza horários', () => {
    expect(parseTimes('18:30, 9:00 ; 12h 25:00 abc 9:00')).toEqual(['09:00', '12:00', '18:30'])
    expect(parseTimes('')).toEqual([])
  })

  it('pilares: uma linha por item', () => {
    expect(parseLines(' A \n\nB\n')).toEqual(['A', 'B'])
  })

  it('marca o destaque entre asteriscos', () => {
    expect(highlightParts('em *2 min*.')).toEqual([
      { text: 'em ', accent: false },
      { text: '2 min', accent: true },
      { text: '.', accent: false },
    ])
  })
})
