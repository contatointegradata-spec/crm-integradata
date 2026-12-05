# Importar empresas (planilha)

A prospecção é feita fora do CRM (ex.: o buscador de CNPJ no Colab) e entra por
**Empresas › Importar**. Modelo pronto: [`docs/modelos/empresas.csv`](modelos/empresas.csv).

## Arquivo

- **CSV**, primeira linha com os nomes das colunas, até **5.000 linhas** por importação.
- Separador `;` (padrão do Excel em português) ou `,`. Codificação UTF-8 ou a padrão do Excel.
- Excel: *Arquivo › Salvar como › CSV UTF-8 (delimitado por vírgulas)*. Google Planilhas:
  *Arquivo › Fazer download › CSV*.
- Com os nomes abaixo o CRM liga cada coluna sozinho; com outros nomes, você escolhe o campo na
  tela de mapeamento. Colunas sem campo são ignoradas.

## Colunas

| Coluna | Obrigatória | Formato aceito | Exemplo |
| --- | --- | --- | --- |
| `Nome fantasia` | sim* | texto (até 200) | Clínica Exemplo |
| `Razão social` | | texto | CLINICA EXEMPLO LTDA |
| `CNPJ` | | 14 dígitos, com ou sem pontuação, **dígitos verificadores válidos** | 11.222.333/0001-81 |
| `E-mail` | | e-mail válido | contato@clinicaexemplo.com.br |
| `Telefone` | | DDD + número; celular com o 9; vira `+55…` | (34) 99876-5432 |
| `Site` | | domínio ou URL | clinicaexemplo.com.br |
| `Instagram` | | `@perfil` ou link | @clinicaexemplo |
| `Segmento` | | texto (até 100) | Clínica médica |
| `Porte` | | `MEI`, `ME`/`Microempresa`, `EPP`/`Pequeno porte`, `Médio`, `Grande` | ME |
| `Endereço` | | texto (até 300) | Rua Major Gote, 100 - Centro |
| `Cidade` | | texto | Patos de Minas |
| `UF` | | sigla | MG |
| `CEP` | | 8 dígitos, com ou sem hífen | 38700-001 |
| `Origem` | | texto (se vazio, usa a origem da tela) | Prospecção CNPJ |
| `Tags` | | separadas por vírgula — **deixe vazio** para não disparar automações | |
| `Observações` | | texto livre (CNAE, abertura, sinais, mensagem sugerida) | CNAE 8630503 · … |
| `cf_<chave>` | | campo personalizado de empresa (chave em Configurações › Campos personalizados) | |

\* Se `Nome fantasia` estiver vazio, o CRM usa a `Razão social`.

## Na tela

1. **Se já existir** (mesmo CNPJ): *pular* (padrão), *atualizar* (preenche os campos vazios/novos
   e soma tags) ou *criar mesmo assim*.
2. **Tags para todos**: deixe vazio para as empresas entrarem sem tag.
3. **Simular** valida tudo e lista os erros por linha, sem gravar. Depois, **Importar**.

Empresas importadas **não** criam contato, não disparam webhook nem automação (só automações de
tag, se você colocar tags). Linhas com erro não impedem as outras.

## Do buscador de CNPJ (Colab) para o modelo

| Coluna do xlsx do buscador | Coluna do modelo |
| --- | --- |
| Nome fantasia (ou Empresa) | `Nome fantasia` |
| Razao social | `Razão social` |
| CNPJ | `CNPJ` |
| E-mail | `E-mail` |
| Celular provavel, senão Telefone | `Telefone` |
| Segmento | `Segmento` |
| Porte (`ME`, `EPP`, `DEMAIS` → deixe vazio) | `Porte` |
| Endereco | `Endereço` (cidade/UF em colunas próprias, se separar) |
| CNAE principal, Inicio da atividade, Observacao | `Observações` |
