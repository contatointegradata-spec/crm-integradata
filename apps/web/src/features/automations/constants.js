/** Textos das automações (a API só conhece as chaves). */
export const OPS = {
  equals: 'é igual a',
  not_equals: 'é diferente de',
  contains: 'contém',
  not_contains: 'não contém',
  is_empty: 'está vazio',
  not_empty: 'está preenchido',
}
export const VALUELESS = ['is_empty', 'not_empty']

export const ACTIONS = {
  create_task: 'Criar tarefa',
  add_tag: 'Adicionar tag ao contato',
  move_stage: 'Mover oportunidade de etapa',
  assign_owner: 'Definir responsável',
  call_webhook: 'Chamar webhook (n8n)',
  prospect_whatsapp: 'Prospectar no WhatsApp (fila do nicho)',
}

export const RUN_STATUS = {
  pending: { label: 'Na fila', tone: 'warning' },
  success: { label: 'Executada', tone: 'success' },
  skipped: { label: 'Ignorada', tone: 'neutral' },
  error: { label: 'Erro', tone: 'danger' },
}

export function describeAction(action, { stages = [], users = [], niches = [] } = {}) {
  const p = action.params ?? {}
  switch (action.type) {
    case 'create_task':
      return `Criar tarefa “${p.title ?? ''}”${p.due_days ? ` (prazo +${p.due_days}d)` : ''}`
    case 'add_tag':
      return `Adicionar a tag “${p.tag ?? ''}”`
    case 'move_stage':
      return `Mover para “${stages.find((s) => s.id === p.stage_id)?.name ?? 'etapa'}”`
    case 'assign_owner':
      return `Responsável: ${users.find((u) => u.id === p.user_id)?.name ?? 'usuário'}`
    case 'call_webhook':
      return `Chamar ${p.url ?? 'webhook'}`
    case 'prospect_whatsapp':
      return `Pôr na fila do nicho “${niches.find((n) => n.id === p.niche_id)?.name ?? 'nicho'}”`
    default:
      return action.type
  }
}
