import { describe, expect, it } from 'vitest'

import { COMPANY_TEMPLATE, IMPORT_FIELDS, guessMapping, mapRows } from './fields'

describe('mapeamento da importação', () => {
  it('adivinha pelo cabeçalho, sem repetir campo', () => {
    const mapping = guessMapping(
      ['Nome Completo', 'E-mail', 'Celular', 'Telefone', 'Razão', 'cf_x'],
      IMPORT_FIELDS.contacts,
    )
    expect(mapping).toEqual({
      'Nome Completo': 'name',
      'E-mail': 'email',
      Celular: 'phone',
      Telefone: '',
      Razão: '',
      cf_x: '',
    })
    expect(guessMapping(['Razão Social', 'CNPJ'], IMPORT_FIELDS.companies)).toEqual({
      'Razão Social': 'legal_name',
      CNPJ: 'cnpj',
    })
  })

  it('aplica o mapeamento e junta colunas no mesmo campo', () => {
    const rows = [{ Nome: 'Ana', 'Tag 1': 'vip', 'Tag 2': 'sp', Lixo: 'x' }]
    const mapping = { Nome: 'name', 'Tag 1': 'tags', 'Tag 2': 'tags', Lixo: '' }
    expect(mapRows(rows, mapping)).toEqual([{ name: 'Ana', tags: 'vip, sp' }])
  })

  it('reconhece a planilha modelo de empresas (inclusive "E-mail" com hífen)', () => {
    const headers = COMPANY_TEMPLATE[0]
    const mapping = guessMapping(headers, IMPORT_FIELDS.companies)
    expect(Object.values(mapping).filter((k) => !k)).toEqual([])
    expect(mapping['E-mail']).toBe('email')
  })
})
