# Deploy na VPS (Hostinger) — CI/CD com GitHub Actions

## Como funciona

```
git push main ──► CI (lint, testes, build) ──verde──► Deploy
                                                     │
          GitHub Actions: build das imagens api + web (com cache)
                          docker save | gzip  ─── scp ───►  VPS /opt/crm-integradata/.incoming
                                                     │
          VPS (remote-deploy.sh): docker load → backup do banco → docker compose up
                                  → API aplica migrações → espera /readyz
                                  → OK: limpa imagens antigas | FALHOU: volta para a versão anterior
                                                     │
          GitHub Actions: confere https://SEU_DOMINIO/healthz
```

- **Nada de código-fonte nem segredo do GitHub fica na VPS.** Só as imagens prontas, os arquivos
  de compose/infra e o `.env` de produção (que nunca sai da VPS).
- **Sem registry** (Docker Hub/GHCR): as imagens vão direto por SSH. Ver ADR-014.
- O deploy roda sozinho a cada push na `main` com CI verde, ou à mão em
  **Actions → Deploy → Run workflow**.

## Configuração (uma vez só) — VPS da Integradata

A VPS já tem o nginx compartilhado **`clinicmedia_nginx`** nas portas 80/443 (n8n, Evolution,
ClinicPro, site...). O CRM segue o mesmo padrão dos outros projetos:

- O container `proxy` do CRM **não abre porta**. Ele entra na rede `integradata_proxy` com o apelido
  `integradata-crm`, e o nginx encaminha `crm.integradata.app.br` para ele.
- O bloco do domínio é inserido em `/root/clinicmedia/nginx.conf` por
  `infra/deploy/setup-crm-nginx.sh`, que faz backup, valida com `nginx -t` e desfaz sozinho se algo falhar.
- O certificado usa o certbot em container e as pastas `/opt/integradata-automation/certbot/`.
  O cron de renovação diária que já existe cobre o novo certificado.

O DNS `crm.integradata.app.br → 2.25.185.223` já existe.

### 1. Enviar os scripts e preparar a VPS (do seu Mac)

```bash
cd "/Users/kelvenpereiradasilva/Documents/crm - integradata"
scp infra/deploy/bootstrap-vps.sh infra/deploy/setup-crm-nginx.sh root@2.25.185.223:/root/
ssh root@2.25.185.223 'bash /root/bootstrap-vps.sh crm.integradata.app.br'
```

O bootstrap detecta o `clinicmedia_nginx` (modo `nginx`) e cria `/opt/crm-integradata` com o `.env`
de produção, incluindo `SECRET_KEY` e senha do Postgres aleatórias. No final ele imprime o que cadastrar no GitHub.

### 2. Domínio e HTTPS no nginx (na VPS)

```bash
bash /root/setup-crm-nginx.sh http
EMAIL=contatointegradata@gmail.com bash /root/setup-crm-nginx.sh cert
bash /root/setup-crm-nginx.sh https
```

Até o primeiro deploy, `https://crm.integradata.app.br` responde **502**, o que é normal.

> **Vídeos em anúncios (até 100 MB):** o script libera 120 MB só na rota
> `/api/v1/marketing/media`. Instalações feitas antes dessa mudança precisam rodar de novo
> `bash /root/setup-crm-nginx.sh https` (com o script atualizado copiado para `/root/`).

### 3. Secrets e variables no GitHub

Repositório do CRM → **Settings → Secrets and variables → Actions**:

| Aba | Nome | Valor |
|---|---|---|
| Secrets | `VPS_HOST` | `2.25.185.223` |
| Secrets | `VPS_USER` | `root` |
| Secrets | `VPS_SSH_KEY` | a mesma chave dos outros projetos (`cat /root/.ssh/github_actions_site`) |
| Secrets | `VPS_KNOWN_HOSTS` | *(opcional, recomendado)* linhas impressas pelo bootstrap |
| Variables | `CRM_URL` | `https://crm.integradata.app.br` |

### 4. Primeiro deploy

`git push` na `main`, ou **Actions → Deploy → Run workflow**. Quando terminar, crie seu usuário:

```bash
ssh root@2.25.185.223
cd /opt/crm-integradata
docker compose exec api python -m app.cli create-admin --email voce@integradata.com.br --name "Seu Nome"
```

> ⚠️ O `/root/clinicmedia/nginx.conf` pertence ao projeto ClinicPro. Se um deploy dele sobrescrever
> o arquivo, o CRM (e o site) saem do ar. Para voltar: `bash /root/setup-crm-nginx.sh https`.
> A solução definitiva é levar os blocos para o `nginx.conf` do repositório do ClinicPro.

### Outros cenários (outra VPS)

O bootstrap escolhe o modo sozinho. Para forçar um: `PROXY_MODE=... bash bootstrap-vps.sh dominio`.

| Modo | Quando | Quem faz o HTTPS |
|---|---|---|
| `nginx` | nginx em container nas portas 80/443 (o caso desta VPS) | o nginx existente, via `setup-crm-nginx.sh` |
| `traefik` | Traefik em container (ex.: template do n8n da Hostinger) | o Traefik existente, via labels |
| `external` | nginx/Apache instalado no host | o seu proxy → `http://127.0.0.1:8080` |
| `caddy` | portas 80/443 livres | o Caddy do CRM (Let's Encrypt automático) |

Com `DEPLOY_USER=deploy`, o bootstrap cria um usuário dedicado e uma chave SSH só para o CRM.

## Operação no dia a dia (na VPS)

Sempre dentro de `/opt/crm-integradata` (o `COMPOSE_FILE` do `.env` já escolhe os arquivos certos):

```bash
docker compose ps                    # status
docker compose logs -f api           # logs da API
docker compose restart api           # reiniciar um serviço
./infra/backup.sh                    # backup manual (infra/backups/, mantém 14)
grep IMAGE_TAG .env                  # versão no ar (= início do hash do commit)
```

**Rollback manual** para uma versão anterior que ainda esteja na VPS:

```bash
docker image ls integradata-crm/api              # versões disponíveis (atual + anterior)
sed -i 's/^IMAGE_TAG=.*/IMAGE_TAG=<tag>/' .env
docker compose up -d --no-build
```

Ou rode o workflow Deploy de novo a partir de um commit antigo.

**Restaurar backup:**

```bash
gunzip -c infra/backups/crm-AAAAMMDD-HHMMSS.sql.gz \
  | docker compose exec -T postgres psql -U crm -d crm
```

**Backup automático diário:** o `remote-deploy.sh` instala sozinho (e sem duplicar) esta linha no
crontab do root a cada deploy. Para não instalar, `BACKUP_CRON=off` no `.env`.

```
30 3 * * * cd /opt/crm-integradata && ./infra/backup.sh >> /var/log/crm-backup.log 2>&1
```

- `BACKUP_KEEP` (padrão 14) define quantos backups ficam na VPS.
- Cada arquivo passa por `gzip -t`; backup corrompido gera erro no log.
- **Cópia para fora da VPS (recomendado):** instale o rclone (`curl https://rclone.org/install.sh | sudo bash`),
  rode `rclone config` (ex.: remoto `gdrive` no Google Drive) e defina no `.env`
  `BACKUP_RCLONE_REMOTE=gdrive:crm-backups`. O próximo backup já é copiado.

## Modo `external` (Nginx no host)

Exemplo de bloco Nginx (o certificado fica por conta do certbot/seu setup):

```nginx
server {
    server_name crm.integradata.com.br;
    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        client_max_body_size 20m;
    }
}
```

## Cuidados

- **Migrações compatíveis:** o rollback automático volta o *código*, mas migrações já aplicadas
  continuam no banco. Escreva migrações que a versão anterior tolere (adicionar coluna nullable,
  não renomear/remover na mesma versão). Há sempre um backup feito logo antes do deploy.
- O usuário `deploy` está no grupo `docker`, o que na prática equivale a root na VPS. A chave
  dele deve existir só no GitHub (Environment secret).
- Postgres e Redis **não** publicam portas no host em produção; acesso só pela rede interna.
- Logs dos containers são limitados a 5 × 10 MB por serviço.
