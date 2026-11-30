import { expect, test } from '@playwright/test'

const EMAIL = process.env.E2E_EMAIL ?? 'admin@integradata.local'
const PASSWORD = process.env.E2E_PASSWORD ?? 'admin-dev-12345'

test('cadastrar contato, registrar nota, criar e concluir tarefa', async ({ page }) => {
  const name = `E2E ${Date.now()}`
  // Telefone único por execução (o CRM avisa quando o telefone já existe).
  const digits = String(Date.now()).slice(-8)
  const phone = `(34) 9${digits.slice(0, 4)}-${digits.slice(4)}`

  await page.goto('/login')
  await page.getByLabel('E-mail').fill(EMAIL)
  await page.getByLabel('Senha').fill(PASSWORD)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page).toHaveURL(/\/$/)

  // Novo contato pela paleta (tecla N)
  await page.locator('body').press('n')
  await page.keyboard.type('novo contato')
  await page.keyboard.press('Enter')
  const dialog = page.getByRole('dialog', { name: 'Novo contato' })
  await dialog.getByLabel('Nome').fill(name)
  await dialog.getByLabel('Telefone').fill(phone)
  await dialog.getByRole('button', { name: 'Criar contato' }).click()
  await expect(dialog).toBeHidden()

  // Busca global encontra pelo telefone
  await page.keyboard.press('ControlOrMeta+k')
  await page.keyboard.type(`9${digits}`)
  await page.getByRole('option', { name: new RegExp(name) }).click()
  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible()

  // Nota na timeline
  await page.getByLabel('Registro na timeline').fill('Primeira conversa pelo WhatsApp.')
  await page.getByRole('button', { name: 'Registrar' }).click()
  await expect(page.getByText('Primeira conversa pelo WhatsApp.')).toBeVisible()

  // Edição inline (Enter salva)
  await page.getByRole('button', { name: 'Editar Cidade' }).click()
  await page.keyboard.type('Patos de Minas')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Editar Cidade' })).toContainText('Patos de Minas')

  // Tarefa vinculada, concluída na aba Tarefas
  await page.getByRole('button', { name: 'Tarefa', exact: true }).click()
  const taskDialog = page.getByRole('dialog', { name: 'Nova tarefa' })
  await taskDialog.getByLabel('O que precisa ser feito?').fill('Enviar proposta')
  await taskDialog.getByRole('button', { name: 'Criar tarefa' }).click()
  await page.getByRole('tab', { name: 'Tarefas' }).click()
  await page.getByRole('button', { name: 'Concluir: Enviar proposta' }).click()
  await expect(page.getByRole('button', { name: 'Reabrir: Enviar proposta' })).toBeVisible()

  // Conclusão aparece na timeline
  await page.getByRole('tab', { name: 'Timeline' }).click()
  await expect(page.getByText('Tarefa concluída: Enviar proposta')).toBeVisible()
})
