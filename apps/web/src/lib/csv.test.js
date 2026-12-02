import { describe, expect, it } from 'vitest'

import { detectDelimiter, parseCsv, parseCsvWithHeader, toCsv } from './csv'

describe('csv', () => {
  it('detecta ponto e vírgula do Excel pt-BR', () => {
    expect(detectDelimiter('nome;email\nAna;a@x.com')).toBe(';')
    expect(detectDelimiter('nome,email')).toBe(',')
    expect(detectDelimiter('nome\temail')).toBe('\t')
  })

  it('lida com aspas, aspas escapadas, quebras de linha e BOM', () => {
    const text = '﻿nome;obs\r\n"Silva; Ana";"disse ""oi""\ne saiu"\n\nBeto;\n'
    expect(parseCsv(text)).toEqual([
      ['nome', 'obs'],
      ['Silva; Ana', 'disse "oi"\ne saiu'],
      ['Beto', ''],
    ])
  })

  it('monta objetos pelo cabeçalho', () => {
    const { headers, rows } = parseCsvWithHeader('Nome,E-mail,\nAna,a@x.com,extra\nBeto')
    expect(headers).toEqual(['Nome', 'E-mail', 'Coluna 3'])
    expect(rows[0]).toEqual({ Nome: 'Ana', 'E-mail': 'a@x.com', 'Coluna 3': 'extra' })
    expect(rows[1]).toEqual({ Nome: 'Beto', 'E-mail': '', 'Coluna 3': '' })
  })
})

describe('toCsv', () => {
  it('usa ponto e vírgula e escapa aspas, quebras e separadores', () => {
    expect(
      toCsv([
        ['a', 'b;c'],
        ['x"y', null],
      ]),
    ).toBe('a;"b;c"\r\n"x""y";')
  })
})
