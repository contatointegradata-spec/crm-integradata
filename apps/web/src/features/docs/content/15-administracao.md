## Administração do servidor

Esta parte é para quem cuida da VPS (o CRM roda em Docker em `/opt/crm-integradata`).

### Deploy automático

Todo push na branch `main` passa pelo CI (lint, testes, migrações, build) e, se estiver verde, o
workflow **Deploy** publica na VPS:

1. backup do banco;
2. sobe a nova versão (as migrações rodam sozinhas);
3. espera a API responder em `/readyz`;
4. se não subir, **volta sozinho** para a versão anterior.

Também dá para rodar o Deploy manualmente em GitHub › Actions › Deploy › Run workflow.

### Variáveis de ambiente

Ficam no `.env` da VPS (modelo completo e comentado em `.env.example` no repositório). Depois de
editar:

```
cd /opt/crm-integradata
docker compose up -d --force-recreate api worker
```

O `restart` **não** relê o `.env`. Variáveis importantes: `SECRET_KEY`, `ENCRYPTION_KEY` (guarde
uma cópia: sem ela os tokens da Meta e do Google precisam ser reconectados), `ANTHROPIC_API_KEY`,
`GOOGLE_PLACES_API_KEY`, `FOLLOWUP_DAILY_LIMIT`, `MEETING_*`.

### Backup

- **Automático todo dia às 03:30** (o deploy instala o agendamento sozinho) e antes de cada deploy.
- Fica em `/opt/crm-integradata/infra/backups/`, guardando os últimos 14 (`BACKUP_KEEP`).
- **Cópia para fora da VPS** (recomendado): instale o `rclone`, configure um destino (ex.: Google
  Drive) com `rclone config` e coloque no `.env` `BACKUP_RCLONE_REMOTE=gdrive:crm-backups`.
- Backup manual: `./infra/backup.sh`. Log: `/var/log/crm-backup.log`.

Restaurar um backup:

```
gunzip -c infra/backups/crm-AAAAMMDD-HHMMSS.sql.gz | docker compose exec -T postgres psql -U crm -d crm
```

### Segurança

- HTTPS em tudo; cabeçalhos de proteção (HSTS, anti-iframe nas telas, nosniff).
- Sessão por cookie seguro com proteção CSRF; login com limite de tentativas.
- Senhas com hash forte; tokens da Meta e do Google criptografados (`ENCRYPTION_KEY`).
- Webhooks assinados (HMAC) nos dois sentidos; captura com token por fonte e limite por minuto.
- Proteção contra SSRF nos webhooks de saída (não chama endereços internos).
- Log de auditoria de todas as ações sensíveis.
- Se um token ou segredo aparecer em print ou conversa, **gere outro**: API Keys, tokens de
  captura e segredos de webhook têm botão para isso.

### Saúde do sistema

| Endereço   | Para quê                               |
| ---------- | -------------------------------------- |
| `/healthz` | A API está de pé                       |
| `/readyz`  | API pronta (banco e Redis respondendo) |

```
docker compose ps
docker compose logs -f api worker
```
