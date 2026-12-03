import { describe, expect, it } from 'vitest'

import { inline, renderMarkdown, slugify } from './markdown'

describe('markdown da documentação', () => {
  it('escapa HTML e bloqueia links perigosos', () => {
    expect(inline('<script>x</script>')).toBe('&lt;script&gt;x&lt;/script&gt;')
    expect(inline('[a](javascript:alert(1))')).toContain('href="#"')
    expect(inline('[site](https://x.com)')).toContain('target="_blank"')
    expect(inline('[tela](/contatos)')).toBe('<a href="/contatos">tela</a>')
  })

  it('formata código, negrito e itálico', () => {
    expect(inline('use `**isso**` e **aquilo**')).toBe(
      'use <code>**isso**</code> e <strong>aquilo</strong>',
    )
    expect(inline('um *destaque* aqui')).toBe('um <em>destaque</em> aqui')
  })

  it('gera títulos com âncora, listas, tabelas e código', () => {
    const { html, headings } = renderMarkdown(
      [
        '## Lead Ads → CRM',
        'Texto que',
        'continua.',
        '',
        '- um',
        '- dois',
        '',
        '1. primeiro',
        '',
        '| A | B |',
        '|---|---|',
        '| 1 | 2 |',
        '',
        '```',
        '<b>cru</b>',
        '```',
        '> Aviso',
      ].join('\n'),
    )
    expect(headings).toEqual([{ id: 'lead-ads-crm', text: 'Lead Ads → CRM', level: 2 }])
    expect(html).toContain('<p>Texto que continua.</p>')
    expect(html).toContain('<ul><li>um</li><li>dois</li></ul>')
    expect(html).toContain('<ol><li>primeiro</li></ol>')
    expect(html).toContain('<th>A</th>')
    expect(html).toContain('<td>2</td>')
    expect(html).toContain('<pre><code>&lt;b&gt;cru&lt;/b&gt;</code></pre>')
    expect(html).toContain('<blockquote>Aviso</blockquote>')
  })

  it('cria âncoras sem acento', () => {
    expect(slugify('Configurações › Integrações')).toBe('configuracoes-integracoes')
  })
})
