import { describe, expect, it } from 'vitest'

import {
  errorMessage,
  fieldErrors,
  formatCnpj,
  formatDue,
  formatPhone,
  initials,
  timeAgo,
  whatsappLink,
} from './format'

describe('format', () => {
  it('telefone, WhatsApp e CNPJ', () => {
    expect(formatPhone('+5534999990000')).toBe('(34) 99999-0000')
    expect(formatPhone('+553438210000')).toBe('(34) 3821-0000')
    expect(formatPhone('+14155550000')).toBe('+14155550000')
    expect(whatsappLink('+5534999990000')).toBe('https://wa.me/5534999990000')
    expect(formatCnpj('11222333000181')).toBe('11.222.333/0001-81')
    expect(formatCnpj('12ABC34501DE35')).toBe('12.ABC.345/01DE-35')
  })

  it('iniciais ignoram títulos', () => {
    expect(initials('Dra. Juliana Prado')).toBe('JP')
    expect(initials('ana')).toBe('A')
    expect(initials('')).toBe('?')
  })

  it('prazo relativo', () => {
    const now = new Date(2026, 10, 30, 10, 0)
    expect(formatDue('2026-11-30', null, now)).toBe('Hoje')
    expect(formatDue('2026-12-01', '14:30:00', now)).toBe('Amanhã, 14:30')
    expect(formatDue('2026-11-29', null, now)).toBe('Ontem')
    expect(formatDue('2026-12-07', null, now)).toMatch(/07 dez/)
  })

  it('tempo relativo', () => {
    const now = new Date('2026-11-30T12:00:00Z')
    expect(timeAgo('2026-11-30T11:59:50Z', now)).toBe('agora')
    expect(timeAgo('2026-11-30T11:55:00Z', now)).toBe('há 5 minutos')
    expect(timeAgo('2026-11-29T12:00:00Z', now)).toBe('ontem')
  })

  it('erros da API', () => {
    const err = {
      code: 'validation_error',
      message: 'Dados inválidos.',
      details: [{ loc: ['body', 'emails', 0, 'email'], msg: 'E-mail inválido.' }],
    }
    expect(errorMessage(err)).toBe('E-mail inválido.')
    expect(fieldErrors(err)).toEqual({ 'emails.0.email': 'E-mail inválido.' })
    expect(fieldErrors({ code: 'invalid_custom_fields', details: { nicho: 'x' } })).toEqual({
      'cf.nicho': 'x',
    })
  })
})
