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
