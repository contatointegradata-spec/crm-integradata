import { describe, expect, it } from 'vitest'

import { createSequenceMatcher, isTypingTarget } from './hotkeys'

describe('createSequenceMatcher', () => {
  const sequences = ['g c', 'g e', '?', 'n']

  it('reconhece tecla única', () => {
    const feed = createSequenceMatcher(sequences)
    expect(feed('?', 0)).toBe('?')
    expect(feed('N', 10)).toBe('n')
  })

  it('reconhece sequência dentro do tempo', () => {
    const feed = createSequenceMatcher(sequences, 1000)
    expect(feed('g', 0)).toBeNull()
    expect(feed('c', 500)).toBe('g c')
  })

  it('descarta sequência depois do tempo limite', () => {
    const feed = createSequenceMatcher(sequences, 1000)
    feed('g', 0)
    expect(feed('c', 2000)).toBeNull()
  })

  it('recomeça quando a sequência não leva a nada', () => {
    const feed = createSequenceMatcher(sequences)
    feed('g', 0)
    expect(feed('n', 100)).toBe('n')
    feed('x', 200)
    expect(feed('g', 300)).toBeNull()
    expect(feed('e', 400)).toBe('g e')
  })
})

describe('isTypingTarget', () => {
  it('detecta campos de texto', () => {
    expect(isTypingTarget(document.createElement('input'))).toBe(true)
    expect(isTypingTarget(document.createElement('textarea'))).toBe(true)
    expect(isTypingTarget(document.createElement('div'))).toBe(false)
    expect(isTypingTarget(null)).toBe(false)
  })
})
