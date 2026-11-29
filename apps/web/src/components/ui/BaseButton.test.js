import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import BaseButton from './BaseButton.vue'

describe('BaseButton', () => {
  it('renderiza o conteúdo e o tipo', () => {
    const w = mount(BaseButton, { props: { type: 'submit' }, slots: { default: 'Salvar' } })
    expect(w.text()).toBe('Salvar')
    expect(w.attributes('type')).toBe('submit')
  })

  it('fica desabilitado e ocupado durante o carregamento', () => {
    const w = mount(BaseButton, { props: { loading: true }, slots: { default: 'Salvar' } })
    expect(w.attributes('disabled')).toBeDefined()
    expect(w.attributes('aria-busy')).toBe('true')
  })
})
