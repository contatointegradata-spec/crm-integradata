import { expect, test } from '@playwright/test'

const EMAIL = process.env.E2E_EMAIL ?? 'admin@integradata.local'
const PASSWORD = process.env.E2E_PASSWORD ?? 'admin-dev-12345'

test('login, paleta de comandos, atalho e logout', async ({ page }) => {
  await page.goto('/contatos')
  await expect(page).toHaveURL(/\/login\?redirect=/)

  await page.getByLabel('E-mail').fill(EMAIL)
  await page.getByLabel('Senha').fill('senha-errada')
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page.getByRole('alert')).toContainText('incorretos')

  await page.getByLabel('Senha').fill(PASSWORD)
  await page.getByRole('button', { name: 'Entrar' }).click()
  // Volta para a página pedida antes do login
  await expect(page).toHaveURL(/\/contatos$/)
  await expect(page.getByRole('heading', { name: 'Contatos', level: 1 })).toBeVisible()

  // Ctrl/⌘+K abre a paleta; buscar e navegar com Enter
  await page.keyboard.press('ControlOrMeta+k')
  const palette = page.getByRole('dialog', { name: 'Paleta de comandos' })
  await expect(palette).toBeVisible()
  await page.keyboard.type('pipe')
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/pipeline$/)
  await expect(palette).toBeHidden()

  // Sequência G depois H volta para "Hoje"
  await page.locator('body').press('g')
  await page.locator('body').press('h')
  await expect(page).toHaveURL(/\/$/)
  await expect(page.getByRole('heading', { level: 1 })).toContainText(/Bom dia|Boa tarde|Boa noite/)

  // ? abre a folha de atalhos, Esc fecha
  await page.locator('body').press('?')
  await expect(page.getByRole('dialog', { name: 'Atalhos de teclado' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog', { name: 'Atalhos de teclado' })).toBeHidden()

  // Logout pelo menu do usuário
  await page.getByRole('button', { name: /Conta de/ }).click()
  await page.getByRole('menuitem', { name: 'Sair' }).click()
  await expect(page).toHaveURL(/\/login/)
  await page.goto('/')
  await expect(page).toHaveURL(/\/login/)
})
