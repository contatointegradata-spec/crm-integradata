# API — convenções

- Base: `/api/v1`. Documentação interativa (OpenAPI/Swagger) em **`/docs`**; esquema em `/openapi.json`.
- JSON em UTF-8. Datas em ISO 8601 com fuso (UTC no banco).
- IDs são UUID.

## Autenticação

| Cliente | Como autentica |
|---|---|
| Front-end (navegador) | Cookie de sessão `crm_session` (httpOnly) + header `X-CSRF-Token` em métodos que alteram dados |
| n8n, scripts, MCP *(Fase 3/4)* | `Authorization: Bearer <api-key>` |

### Endpoints (Fase 0)

| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/api/v1/auth/login` | `{email, password}` → `{user, csrf_token}` e define o cookie |
| `GET` | `/api/v1/auth/me` | Usuário logado + `csrf_token` (401 se não houver sessão) |
| `POST` | `/api/v1/auth/logout` | Revoga a sessão (exige `X-CSRF-Token`) → 204 |
| `GET` | `/healthz` | Liveness: o processo está de pé |
| `GET` | `/readyz` | Readiness: banco e Redis respondendo (503 se não) |

Exemplo com `curl`:

```bash
curl -c cookies.txt -X POST http://localhost:8080/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@integradata.local","password":"admin-dev-12345"}'
# → {"user": {...}, "csrf_token": "abc..."}

curl -b cookies.txt -X POST http://localhost:8080/api/v1/auth/logout -H 'X-CSRF-Token: abc...'
```

## Erros

Toda falha tem o mesmo formato:

```json
{ "code": "invalid_credentials", "message": "E-mail ou senha incorretos.", "details": null }
```

| HTTP | `code` (exemplos) |
|---|---|
| 401 | `not_authenticated`, `invalid_credentials` |
| 403 | `csrf_failed`, `forbidden` |
| 404 | `not_found` |
| 409 | `email_taken` |
| 422 | `validation_error` (em `details` vai a lista de campos), `weak_password` |
| 429 | `rate_limited` (com header `Retry-After`) |
| 500 | `internal_error` |

`message` é sempre em português e pode ser mostrada ao usuário; `code` é estável para o código tratar.

## Rastreio

Toda resposta tem `X-Request-ID`. Se o cliente mandar um, ele é reaproveitado. O mesmo ID
aparece nos logs JSON da API, facilitando a investigação de erros.

## Próximas convenções (Fase 1+)

- Paginação por cursor: `?limit=50&cursor=<opaco>` → `{ items, next_cursor }`.
- Filtros por query string; ordenação com `?sort=-created_at`.
- `Idempotency-Key` nos endpoints de captura (Fase 3).
