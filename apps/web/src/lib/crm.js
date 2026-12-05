/**
 * Chamadas da API do CRM, agrupadas por recurso, e as chaves do cache (TanStack Query).
 *
 * Convenção das chaves: ['contacts', 'list', filtros] / ['contacts', id] / ['contacts', id, 'timeline'].
 * Depois de salvar algo, invalidamos o prefixo (ex.: ['contacts']) para tudo recarregar.
 */
import { api } from '@/lib/api'

/** Monta "?a=1&tag_id=x&tag_id=y", ignorando vazios. */
export function toQuery(params = {}) {
  const qs = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) value.forEach((v) => qs.append(key, v))
    else qs.append(key, String(value))
  }
  const s = qs.toString()
  return s ? `?${s}` : ''
}

function resource(path) {
  return {
    list: (params) => api(`${path}${toQuery(params)}`),
    get: (id) => api(`${path}/${id}`),
    create: (body, params) => api(`${path}${toQuery(params)}`, { method: 'POST', body }),
    update: (id, body) => api(`${path}/${id}`, { method: 'PATCH', body }),
    remove: (id) => api(`${path}/${id}`, { method: 'DELETE' }),
    restore: (id) => api(`${path}/${id}/restore`, { method: 'POST' }),
  }
}

export const contactsApi = {
  ...resource('/contacts'),
  timeline: (id, cursor) => api(`/contacts/${id}/timeline${toQuery({ cursor })}`),
  bulk: (body) => api('/contacts/bulk', { method: 'POST', body }),
  merge: (body) => api('/contacts/merge', { method: 'POST', body }),
  duplicates: () => api('/duplicates/contacts'),
  exportUrl: (params) => `/api/v1/contacts/export.csv${toQuery(params)}`,
}

export const companiesApi = {
  ...resource('/companies'),
  timeline: (id, cursor) => api(`/companies/${id}/timeline${toQuery({ cursor })}`),
  bulk: (body) => api('/companies/bulk', { method: 'POST', body }),
  merge: (body) => api('/companies/merge', { method: 'POST', body }),
  duplicates: () => api('/duplicates/companies'),
  exportUrl: (params) => `/api/v1/companies/export.csv${toQuery(params)}`,
}

export const tasksApi = {
  ...resource('/tasks'),
  complete: (id) => api(`/tasks/${id}/complete`, { method: 'POST' }),
  reopen: (id) => api(`/tasks/${id}/reopen`, { method: 'POST' }),
}

export const activitiesApi = {
  create: (body) => api('/activities', { method: 'POST', body }),
  update: (id, body) => api(`/activities/${id}`, { method: 'PATCH', body }),
  remove: (id) => api(`/activities/${id}`, { method: 'DELETE' }),
}

export const tagsApi = resource('/tags')
export const customFieldsApi = resource('/custom-fields')

export const importsApi = {
  run: (entity, body) => api(`/imports/${entity}`, { method: 'POST', body }),
}

export const searchApi = (q, limit = 5) => api(`/search${toQuery({ q, limit })}`)
export const todayApi = () => api('/today')
export const usersApi = () => api('/users')

// --- Fase 2: pipeline e contratos -------------------------------------------------------

export const pipelinesApi = {
  list: (params) => api(`/pipelines${toQuery(params)}`),
  create: (body) => api('/pipelines', { method: 'POST', body }),
  update: (id, body) => api(`/pipelines/${id}`, { method: 'PATCH', body }),
  remove: (id) => api(`/pipelines/${id}`, { method: 'DELETE' }),
  addStage: (id, body) => api(`/pipelines/${id}/stages`, { method: 'POST', body }),
  reorderStages: (id, stageIds) =>
    api(`/pipelines/${id}/stage-order`, { method: 'PUT', body: { stage_ids: stageIds } }),
  updateStage: (id, body) => api(`/stages/${id}`, { method: 'PATCH', body }),
  removeStage: (id, moveTo) =>
    api(`/stages/${id}${toQuery({ move_to: moveTo })}`, { method: 'DELETE' }),
}

export const opportunitiesApi = {
  ...resource('/opportunities'),
  move: (id, body) => api(`/opportunities/${id}/move`, { method: 'POST', body }),
  forecast: (pipelineId) => api(`/opportunities/forecast${toQuery({ pipeline_id: pipelineId })}`),
  timeline: (id, cursor) => api(`/opportunities/${id}/timeline${toQuery({ cursor })}`),
  exportUrl: (params) => `/api/v1/opportunities/export.csv${toQuery(params)}`,
}

export const contractsApi = {
  ...resource('/contracts'),
  setStatus: (id, status, reason) =>
    api(`/contracts/${id}/status`, { method: 'POST', body: { status, reason } }),
  rerender: (id) => api(`/contracts/${id}/render`, { method: 'POST' }),
  versions: (id) => api(`/contracts/${id}/versions`),
  timeline: (id, cursor) => api(`/contracts/${id}/timeline${toQuery({ cursor })}`),
  generateInstallments: (id, replace = false) =>
    api(`/contracts/${id}/installments/generate${toQuery({ replace })}`, { method: 'POST' }),
  addInstallment: (id, body) => api(`/contracts/${id}/installments`, { method: 'POST', body }),
  updateInstallment: (id, body) => api(`/installments/${id}`, { method: 'PATCH', body }),
  removeInstallment: (id) => api(`/installments/${id}`, { method: 'DELETE' }),
  runAlerts: () => api('/contracts/alerts/run', { method: 'POST' }),
  pdfUrl: (id, download = true) => `/api/v1/contracts/${id}/pdf${toQuery({ download })}`,
  exportUrl: (params) => `/api/v1/contracts/export.csv${toQuery(params)}`,
}

export const templatesApi = {
  ...resource('/contract-templates'),
  starter: () => api('/contract-templates/starter', { method: 'POST' }),
}
export const clausesApi = resource('/contract-clauses')
export const contractVariablesApi = () => api('/contract-variables')
export const dashboardApi = () => api('/dashboard/summary')

// --- Fase 3: captura de leads, API Keys e webhooks de saída ---

export const captureApi = {
  sources: () => api('/capture/sources'),
  createSource: (body) => api('/capture/sources', { method: 'POST', body }),
  updateSource: (id, body) => api(`/capture/sources/${id}`, { method: 'PATCH', body }),
  rotateToken: (id) => api(`/capture/sources/${id}/rotate-token`, { method: 'POST' }),
  removeSource: (id) => api(`/capture/sources/${id}`, { method: 'DELETE' }),
  events: (params) => api(`/capture/events${toQuery(params)}`),
  reprocess: (id) => api(`/capture/events/${id}/reprocess`, { method: 'POST' }),
}

export const apiKeysApi = {
  list: () => api('/api-keys'),
  create: (body) => api('/api-keys', { method: 'POST', body }),
  revoke: (id) => api(`/api-keys/${id}`, { method: 'DELETE' }),
}

export const webhooksApi = {
  ...resource('/webhooks'),
  events: () => api('/webhooks/events'),
  test: (id) => api(`/webhooks/${id}/test`, { method: 'POST' }),
  deliveries: (id) => api(`/webhooks/${id}/deliveries`),
  retry: (deliveryId) => api(`/webhooks/deliveries/${deliveryId}/retry`, { method: 'POST' }),
}

// --- Fase 3: formulários, automações, relatórios, auditoria, senha ---

export const formsApi = {
  ...resource('/forms'),
}

export const automationsApi = {
  ...resource('/automations'),
  triggers: () => api('/automations/triggers'),
  runs: (params) => api(`/automations/runs${toQuery(params)}`),
}

export const reportsApi = (params) => api(`/dashboard/reports${toQuery(params)}`)

export const auditApi = (params) => api(`/audit${toQuery(params)}`)

export const changePassword = (body) => api('/auth/password', { method: 'POST', body })

// --- Marketing (Meta) ---

// Conta explícita (id ou 'house') para telas que mexem numa conta específica, como a conexão
// da Integradata em Configurações. Sem ela, vale a conta escolhida no topo (lib/api.js).
// O typeof evita que o contexto do TanStack Query (passado como 1º argumento) vire header.
const acct = (account) =>
  typeof account === 'string' && account ? { headers: { 'X-Marketing-Account': account } } : {}

export const marketingApi = {
  connection: (account) => api('/marketing/meta/connection', acct(account)),
  connect: (body, account) =>
    api('/marketing/meta/connect', { method: 'POST', body, ...acct(account) }),
  options: (account) => api('/marketing/meta/options', acct(account)),
  selectAssets: (body, account) =>
    api('/marketing/meta/assets', { method: 'PUT', body, ...acct(account) }),
  disconnect: (account) =>
    api('/marketing/meta/connection', { method: 'DELETE', ...acct(account) }),
  sync: (days = 7, account) =>
    api(`/marketing/meta/sync${toQuery({ days })}`, { method: 'POST', ...acct(account) }),
  // Contas de marketing (Integradata + clientes de tráfego)
  accounts: (params) => api(`/marketing/accounts${toQuery(params)}`),
  createAccount: (body) => api('/marketing/accounts', { method: 'POST', body }),
  updateAccount: (id, body) => api(`/marketing/accounts/${id}`, { method: 'PATCH', body }),
  reportLink: (id) => api(`/marketing/accounts/${id}/report-link`),
  createReportLink: (id) => api(`/marketing/accounts/${id}/report-link`, { method: 'POST' }),
  revokeReportLink: (id) => api(`/marketing/accounts/${id}/report-link`, { method: 'DELETE' }),
  reportPdfUrl: (id, params) => `/api/v1/marketing/accounts/${id}/report.pdf${toQuery(params)}`,
  clientLeads: (id) => api(`/marketing/accounts/${id}/leads`),
  summary: (params) => api(`/marketing/summary${toQuery(params)}`),
  // Imagens e vídeos (vão em bytes; imagem vira JPEG, vídeo MP4/MOV vai como está)
  upload: (file) =>
    api('/marketing/media', {
      method: 'POST',
      rawBody: file,
      headers: {
        'Content-Type': file.type || 'image/jpeg',
        'X-Filename': encodeURIComponent(file.name || 'imagem.jpg'),
      },
    }),
  // Campanhas
  campaigns: (params) => api(`/marketing/campaigns${toQuery(params)}`),
  campaign: (id) => api(`/marketing/campaigns/${id}`),
  setStatus: (id, status) =>
    api(`/marketing/campaigns/${id}/status`, { method: 'POST', body: { status } }),
  setBudget: (adsetId, dailyBudget) =>
    api(`/marketing/adsets/${adsetId}/budget`, {
      method: 'PATCH',
      body: { daily_budget: dailyBudget },
    }),
  // Investimento por rede (Facebook, Instagram...) e onde cada conjunto pode aparecer.
  platforms: (id) => api(`/marketing/campaigns/${id}/platforms`),
  setPlacements: (adsetId, platforms) =>
    api(`/marketing/adsets/${adsetId}/placements`, { method: 'PUT', body: { platforms } }),
  copyAdset: (adsetId, body) => api(`/marketing/adsets/${adsetId}/copy`, { method: 'POST', body }),
  geo: (q) => api(`/marketing/geo${toQuery({ q })}`),
  leadForms: () => api('/marketing/lead-forms'),
  preview: (body) => api('/marketing/campaigns/preview', { method: 'POST', body }),
  /** A conta de anúncios pode anunciar? { ok, message, billing_url } */
  billing: () => api('/marketing/meta/billing'),
  /** Foto da Página ou do Instagram, servida pelo CRM (`<img>` não manda o header da conta). */
  avatarUrl: (kind, account) =>
    `/api/v1/marketing/meta/avatar/${kind}${account ? `?account=${encodeURIComponent(account)}` : ''}`,
  createCampaign: (body) => api('/marketing/campaigns', { method: 'POST', body }),
  // Catálogo de objetivos (objetivo → local da conversão → meta de desempenho)
  goals: () => api('/marketing/goals'),
  interests: (q) => api(`/marketing/interests${toQuery({ q })}`),
  // Pixel e Conversions API
  pixel: () => api('/marketing/pixel'),
  pixels: () => api('/marketing/pixels'),
  createPixel: (name) => api('/marketing/pixels', { method: 'POST', body: { name } }),
  updatePixel: (body) => api('/marketing/pixel', { method: 'PUT', body }),
  testPixel: () => api('/marketing/pixel/test', { method: 'POST' }),
  // Públicos (remarketing)
  audiences: () => api('/marketing/audiences'),
  audienceOptions: () => api('/marketing/audiences/options'),
  syncAudiences: () => api('/marketing/audiences/sync', { method: 'POST' }),
  createAudience: (body) => api('/marketing/audiences', { method: 'POST', body }),
  uploadAudience: (id) => api(`/marketing/audiences/${id}/upload`, { method: 'POST' }),
  removeAudience: (id) => api(`/marketing/audiences/${id}`, { method: 'DELETE' }),
  // Publicações
  posts: (params) => api(`/marketing/posts${toQuery(params)}`),
  createPost: (body) => api('/marketing/posts', { method: 'POST', body }),
  updatePost: (id, body) => api(`/marketing/posts/${id}`, { method: 'PATCH', body }),
  removePost: (id) => api(`/marketing/posts/${id}`, { method: 'DELETE' }),
  postMetrics: (id) => api(`/marketing/posts/${id}/metrics`, { method: 'POST' }),
  // Estúdio de conteúdo (posts gerados com IA + artes desenhadas pelo CRM)
  studioProfile: () => api('/marketing/studio/profile'),
  saveStudioProfile: (body) => api('/marketing/studio/profile', { method: 'PUT', body }),
  studioPosts: (status = 'draft') => api(`/marketing/studio/posts${toQuery({ status })}`),
  studioGenerate: (body) => api('/marketing/studio/generate', { method: 'POST', body }),
  studioUpdate: (id, body) => api(`/marketing/studio/posts/${id}`, { method: 'PUT', body }),
  studioRemove: (id) => api(`/marketing/studio/posts/${id}`, { method: 'DELETE' }),
  studioSchedule: (body) => api('/marketing/studio/schedule', { method: 'POST', body }),
}

// --- Assistente de IA (chat com as tools do MCP) ---

export const assistantApi = {
  status: () => api('/assistant/status'),
  chat: (body) => api('/assistant/chat', { method: 'POST', body }),
}

// --- Vendas: Kiwify e Shopify (ADR-060) ---

// Prospecção por nicho (ADR-064): roteiros, fila de envios e ritmo
export const prospectingApi = {
  niches: () => api('/prospecting/niches'),
  createNiche: (body) => api('/prospecting/niches', { method: 'POST', body }),
  updateNiche: (id, body) => api(`/prospecting/niches/${id}`, { method: 'PATCH', body }),
  removeNiche: (id) => api(`/prospecting/niches/${id}`, { method: 'DELETE' }),
  items: (params) => api(`/prospecting/items${toQuery(params)}`),
  enqueue: (body) => api('/prospecting/items', { method: 'POST', body }),
  cancel: (id) => api(`/prospecting/items/${id}/cancel`, { method: 'POST' }),
  cancelQueued: (params) =>
    api(`/prospecting/items/cancel-queued${toQuery(params)}`, { method: 'POST' }),
  settings: () => api('/prospecting/settings'),
  saveSettings: (body) => api('/prospecting/settings', { method: 'PUT', body }),
}

export const salesApi = {
  channels: () => api('/sales/channels'),
  saveChannel: (provider, body) => api(`/sales/channels/${provider}`, { method: 'PUT', body }),
  orders: (params) => api(`/sales/orders${toQuery(params)}`),
  summary: (params) => api(`/sales/summary${toQuery(params)}`),
}

// Catálogo de serviços (usado pelo atendimento do n8n) e Google Agenda
export const servicesApi = {
  ...resource('/services'),
  bulk: (items) => api('/services/bulk', { method: 'POST', body: { items } }),
}
export const googleApi = {
  status: () => api('/google/status'),
  saveClient: (body) => api('/google/client', { method: 'PUT', body }),
  start: () => api('/google/oauth/start', { method: 'POST' }),
  disconnect: () => api('/google/connection', { method: 'DELETE' }),
  today: () => api('/calendar/today'),
}
