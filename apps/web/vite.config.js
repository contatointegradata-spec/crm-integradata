import { fileURLToPath, URL } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vite'

// Em dev o Vite repassa /api (e afins) para o FastAPI, então front e API ficam na
// mesma origem — igual à produção atrás do Caddy. Isso simplifica cookies e CSRF.
const apiTarget = process.env.VITE_API_PROXY ?? 'http://127.0.0.1:8000'
const proxied = ['/api', '/healthz', '/readyz', '/docs', '/openapi.json', '/mcp']

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    host: true,
    proxy: Object.fromEntries(proxied.map((p) => [p, { target: apiTarget }])),
    // Atrás do Caddy no Docker (make dev) o HMR precisa saber a porta pública.
    hmr: process.env.VITE_HMR_CLIENT_PORT
      ? { clientPort: Number(process.env.VITE_HMR_CLIENT_PORT) }
      : undefined,
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.js'],
  },
})
