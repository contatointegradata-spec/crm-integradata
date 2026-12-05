/**
 * Campos que a importação de CSV aceita e os sinônimos usados para adivinhar o
 * mapeamento a partir do cabeçalho da planilha ("E-mail", "Celular", "Razão Social"...).
 */
import { normalize } from '@/lib/commands'

export const IMPORT_FIELDS = {
  contacts: [
    {
      key: 'name',
      label: 'Nome',
      required: true,
      aliases: ['nome', 'nome completo', 'contato', 'name', 'cliente'],
    },
    { key: 'email', label: 'E-mail', aliases: ['email', 'e-mail', 'e mail', 'correio'] },
    {
      key: 'email2',
      label: 'E-mail adicional',
      aliases: ['email 2', 'emails adicionais', 'outro email'],
    },
    {
      key: 'phone',
      label: 'Telefone',
      aliases: ['telefone', 'fone', 'celular', 'phone', 'tel', 'numero'],
    },
    {
      key: 'whatsapp',
      label: 'WhatsApp (sim/não ou número)',
      aliases: ['whatsapp', 'whats', 'zap', 'wpp'],
    },
    {
      key: 'phone2',
      label: 'Telefone adicional',
      aliases: ['telefone 2', 'telefones adicionais', 'fixo'],
    },
    { key: 'job_title', label: 'Cargo', aliases: ['cargo', 'funcao', 'job title', 'profissao'] },
    {
      key: 'company',
      label: 'Empresa (nome)',
      aliases: ['empresa', 'company', 'organizacao', 'negocio'],
    },
    { key: 'city', label: 'Cidade', aliases: ['cidade', 'municipio', 'city'] },
    { key: 'state', label: 'UF', aliases: ['uf', 'estado', 'state'] },
    { key: 'status', label: 'Status', aliases: ['status', 'situacao', 'etapa'] },
    { key: 'source', label: 'Origem', aliases: ['origem', 'fonte', 'source', 'canal'] },
    {
      key: 'tags',
      label: 'Tags (separadas por vírgula)',
      aliases: ['tags', 'etiquetas', 'marcadores'],
    },
    {
      key: 'notes',
      label: 'Observações',
      aliases: ['observacoes', 'obs', 'notas', 'anotacoes', 'notes'],
    },
  ],
  companies: [
    {
      key: 'name',
      label: 'Nome fantasia',
      required: true,
      aliases: ['nome', 'nome fantasia', 'fantasia', 'empresa', 'name'],
    },
    { key: 'legal_name', label: 'Razão social', aliases: ['razao social', 'razao'] },
    { key: 'cnpj', label: 'CNPJ', aliases: ['cnpj'] },
    { key: 'email', label: 'E-mail', aliases: ['email', 'e-mail'] },
    { key: 'phone', label: 'Telefone', aliases: ['telefone', 'fone', 'celular', 'phone'] },
    { key: 'website', label: 'Site', aliases: ['site', 'website', 'url'] },
    { key: 'instagram', label: 'Instagram', aliases: ['instagram', 'insta'] },
    {
      key: 'segment',
      label: 'Segmento / nicho',
      aliases: ['segmento', 'nicho', 'ramo', 'categoria'],
    },
    { key: 'size', label: 'Porte', aliases: ['porte', 'tamanho'] },
    { key: 'address', label: 'Endereço', aliases: ['endereco', 'logradouro', 'address'] },
    { key: 'city', label: 'Cidade', aliases: ['cidade', 'municipio'] },
    { key: 'state', label: 'UF', aliases: ['uf', 'estado'] },
    { key: 'zip_code', label: 'CEP', aliases: ['cep'] },
    { key: 'source', label: 'Origem', aliases: ['origem', 'fonte'] },
    { key: 'tags', label: 'Tags (separadas por vírgula)', aliases: ['tags', 'etiquetas'] },
    { key: 'notes', label: 'Observações', aliases: ['observacoes', 'obs', 'notas'] },
  ],
}

/**
 * Planilha modelo de empresas (cabeçalhos reconhecidos + 1 linha de exemplo).
 * O mesmo conteúdo está em docs/modelos/empresas.csv.
 */
export const COMPANY_TEMPLATE = [
  [
    'Nome fantasia',
    'Razão social',
    'CNPJ',
    'E-mail',
    'Telefone',
    'Site',
    'Instagram',
    'Segmento',
    'Porte',
    'Endereço',
    'Cidade',
    'UF',
    'CEP',
    'Origem',
    'Tags',
    'Observações',
  ],
  [
    'Clínica Exemplo',
    'CLINICA EXEMPLO LTDA',
    '11.222.333/0001-81',
    'contato@clinicaexemplo.com.br',
    '(34) 99876-5432',
    'clinicaexemplo.com.br',
    '@clinicaexemplo',
    'Clínica médica',
    'ME',
    'Rua Major Gote, 100 - Centro',
    'Patos de Minas',
    'MG',
    '38700-001',
    'Prospecção CNPJ',
    '',
    'CNAE 8630503 · aberta em 10/03/2026 · celular direto',
  ],
]

/**
 * Sugere o campo do CRM para cada coluna do CSV. Cada campo só é usado uma vez.
 * @param {string[]} headers
 * @param {{key:string,label:string,aliases?:string[]}[]} fields
 * @returns {Record<string,string>} cabeçalho -> chave do campo ('' = ignorar)
 */
export function guessMapping(headers, fields) {
  const used = new Set()
  const result = {}
  // "E-mail", "e_mail" e "e mail" viram a mesma coisa dos dois lados da comparação.
  const norm = (v) => normalize(v).replace(/[_-]+/g, ' ')
  for (const header of headers) {
    const h = norm(header)
    const field = fields.find(
      (f) =>
        !used.has(f.key) &&
        (norm(f.label) === h || f.key === h || (f.aliases ?? []).map(norm).includes(h)),
    )
    result[header] = field ? field.key : ''
    if (field) used.add(field.key)
  }
  return result
}

/** Aplica o mapeamento: linha do CSV -> objeto com as chaves do CRM. */
export function mapRows(rows, mapping) {
  return rows.map((row) => {
    const out = {}
    for (const [header, key] of Object.entries(mapping)) {
      if (!key) continue
      const value = row[header]
      // Duas colunas no mesmo campo (ex.: "Tag 1" e "Tag 2") são juntadas.
      out[key] = out[key] && value ? `${out[key]}, ${value}` : (value ?? out[key] ?? '')
    }
    return out
  })
}
