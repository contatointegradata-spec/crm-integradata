import { describe, expect, it } from 'vitest'

import { filterCommands, groupCommands, normalize } from './commands'

const cmds = [
  { id: 'a', label: 'Contatos', group: 'Navegar' },
  { id: 'b', label: 'Novo contato', group: 'Criar', keywords: ['pessoa'] },
  { id: 'c', label: 'Configurações', group: 'Navegar' },
  { id: 'd', label: 'Nova oportunidade', group: 'Criar', keywords: ['negócio'] },
]

describe('normalize', () => {
  it('remove acentos e maiúsculas', () => {
    expect(normalize('  Configurações ')).toBe('configuracoes')
  })
})

describe('filterCommands', () => {
  it('sem busca devolve tudo na ordem original', () => {
    expect(filterCommands(cmds, '')).toEqual(cmds)
  })

  it('ignora acentos', () => {
    expect(filterCommands(cmds, 'configuracoes').map((c) => c.id)).toEqual(['c'])
    expect(filterCommands(cmds, 'negocio').map((c) => c.id)).toEqual(['d'])
  })

  it('exige todas as palavras e usa keywords', () => {
    expect(filterCommands(cmds, 'novo pessoa').map((c) => c.id)).toEqual(['b'])
  })

  it('prioriza rótulo que começa com a busca', () => {
    expect(filterCommands(cmds, 'con').map((c) => c.id)).toEqual(['a', 'c', 'b'])
  })
})

describe('groupCommands', () => {
  it('agrupa mantendo índice plano', () => {
    const groups = groupCommands(cmds)
    expect(groups.map((g) => g.name)).toEqual(['Navegar', 'Criar'])
    expect(groups[1].items.map((i) => i.flatIndex)).toEqual([1, 3])
  })
})
