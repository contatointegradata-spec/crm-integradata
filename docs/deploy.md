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

## Configuração (uma vez só)

### 1. Domínio

Escolha um subdomínio (ex.: `crm.integradata.com.br`) e crie no painel DNS um registro **A**
apontando para o IP da VPS (`2.25.185.223`). A propagação costuma levar minutos.

### 2. Preparar a VPS

Do seu computador, na pasta do projeto:

```bash
scp infra/deploy/bootstrap-vps.sh root@2.25.185.223:/root/
ssh root@2.25.185.223 'bash /root/bootstrap-vps.sh crm.integradata.com.br'
```

O script:
- confere o Docker, cria o usuário **`deploy`** (grupo docker) e a pasta `/opt/crm-integradata`;
- gera uma **chave SSH exclusiva** para o GitHub Actions;
- **detecta quem já usa as portas 80/443** e escolhe o modo:

| Modo | Quando | Quem faz o HTTPS |
|---|---|---|
| `traefik` | Já existe um container Traefik (ex.: o do n8n da Hostinger) | O Traefik existente, via labels |
| `external` | Outro serviço (Nginx/Apache no host) usa 80/443 | O seu proxy → `http://127.0.0.1:8080` |
| `caddy` | Portas 80/443 livres | O Caddy do CRM (Let's Encrypt automático) |

Para forçar um modo: `PROXY_MODE=caddy bash /root/bootstrap-vps.sh crm.integradata.com.br`.

- gera `/opt/crm-integradata/.env` com `SECRET_KEY` e senha do Postgres aleatórias;
- no final, **imprime exatamente o que cadastrar no GitHub**.

### 3. Cadastrar no GitHub

Repositório → **Settings → Environments → New environment** → `production`.

| Tipo | Nome | Valor |
|---|---|---|
| Secret | `VPS_HOST` | `2.25.185.223` |
| Secret | `VPS_PORT` | `22` (ou a porta SSH da VPS) |
| Secret | `VPS_USER` | `deploy` |
| Secret | `VPS_SSH_KEY` | conteúdo de `/root/crm-github-actions-key` na VPS (com `BEGIN`/`END`) |
| Secret | `VPS_KNOWN_HOSTS` | as linhas impressas pelo bootstrap |
| Variable | `CRM_URL` | `https://crm.integradata.com.br` |

Dica: em **Deployment protection rules** você pode exigir sua aprovação antes de cada deploy.

Depois de copiar a chave privada, apague-a da VPS: `shred -u /root/crm-github-actions-key`.

### 4. Primeiro deploy

Faça push na `main` (ou rode **Actions → Deploy → Run workflow**). Ao terminar, crie seu usuário:

```bash
ssh root@2.25.185.223
cd /opt/crm-integradata
docker compose exec api python -m app.cli create-admin --email voce@integradata.com.br --name "Seu Nome"
```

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

**Backup automático diário** (recomendado), no crontab do root (`crontab -e`):

```
30 3 * * * cd /opt/crm-integradata && ./infra/backup.sh >> /var/log/crm-backup.log 2>&1
```

> Os backups ficam na própria VPS. Na Fase 5 entra a cópia para fora (ex.: Google Drive / S3).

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
