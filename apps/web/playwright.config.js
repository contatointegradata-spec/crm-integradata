import { defineConfig, devices } from '@playwright/test'

// E2E do fluxo crítico. Precisa da stack rodando (make dev ou make up) e de um
// usuário admin; ajuste E2E_BASE_URL / E2E_EMAIL / E2E_PASSWORD se necessário.
export default defineConfig({
  testDir: './e2e',
  timeout: 30_000,
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:5173',
    trace: 'retain-on-failure',
  },
  // PW_CHANNEL=chrome usa o Google Chrome instalado em vez de baixar o Chromium.
  projects: [
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        channel: process.env.PW_CHANNEL || undefined,
        // PW_EXECUTABLE_PATH aponta para um Chromium já instalado (ex.: em containers de CI).
        launchOptions: { executablePath: process.env.PW_EXECUTABLE_PATH || undefined },
      },
    },
  ],
})
