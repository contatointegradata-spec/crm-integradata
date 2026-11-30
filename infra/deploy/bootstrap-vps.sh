#!/usr/bin/env bash
# Preparação ÚNICA da VPS para receber o CRM via GitHub Actions.
# Rodar como root na VPS:
#
#   bash bootstrap-vps.sh crm.seudominio.com.br
#
# Pode ser executado de novo sem estragar nada (não sobrescreve .env nem chaves existentes).
#
# O que faz:
#   1. Confere Docker e Docker Compose
#   2. Cria o usuário "deploy" (grupo docker) e a pasta /opt/crm-integradata
#   3. Gera uma chave SSH só para o GitHub Actions entrar como "deploy"
#   4. Detecta quem ocupa as portas 80/443 (Traefik do n8n? Nginx? nada?) e escolhe o modo
#   5. Gera o .env de produção com senhas aleatórias
#   6. Mostra o que cadastrar nos Secrets do GitHub
#
# Variáveis opcionais: PROXY_MODE=caddy|traefik|external, DEPLOY_USER, APP_DIR, SSH_PORT, HOST_IP
set -euo pipefail

DOMAIN="${1:-}"
DEPLOY_USER="${DEPLOY_USER:-deploy}"
APP_DIR="${APP_DIR:-/opt/crm-integradata}"
KEY_FILE="/root/crm-github-actions-key"

log() { printf '\n\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mAVISO:\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31mERRO:\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "Rode como root."
[[ "$DOMAIN" =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || fail "Uso: bash $0 crm.seudominio.com.br"

# --- 1. Docker ---------------------------------------------------------------------
log "Conferindo Docker"
command -v docker >/dev/null || fail "Docker não encontrado. Instale: https://docs.docker.com/engine/install/ubuntu/"
docker compose version >/dev/null 2>&1 || fail "Plugin 'docker compose' não encontrado (apt install docker-compose-plugin)."
docker compose version

# --- 2. Usuário e pasta --------------------------------------------------------------
log "Usuário '$DEPLOY_USER' e pasta $APP_DIR"
if ! id "$DEPLOY_USER" >/dev/null 2>&1; then
  useradd --create-home --shell /bin/bash "$DEPLOY_USER"
  echo "Usuário $DEPLOY_USER criado."
fi
usermod -aG docker "$DEPLOY_USER"
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" -m 750 "$APP_DIR" "$APP_DIR/.incoming" "$APP_DIR/infra" "$APP_DIR/infra/backups"

# --- 3. Chave SSH do GitHub Actions ---------------------------------------------------
log "Chave SSH do GitHub Actions"
if [ ! -f "$KEY_FILE" ]; then
  ssh-keygen -t ed25519 -N "" -C "github-actions-crm-integradata" -f "$KEY_FILE" >/dev/null
  echo "Chave gerada em $KEY_FILE"
fi
SSH_DIR="/home/$DEPLOY_USER/.ssh"
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" -m 700 "$SSH_DIR"
touch "$SSH_DIR/authorized_keys"
PUB="$(cat "$KEY_FILE.pub")"
grep -qF "$PUB" "$SSH_DIR/authorized_keys" || echo "$PUB" >> "$SSH_DIR/authorized_keys"
chown "$DEPLOY_USER:$DEPLOY_USER" "$SSH_DIR/authorized_keys"
chmod 600 "$SSH_DIR/authorized_keys"

# --- 4. Quem está nas portas 80/443? ---------------------------------------------------
log "Detectando proxy existente nas portas 80/443"
LISTENERS="$(ss -ltnpH '( sport = :80 or sport = :443 )' 2>/dev/null || true)"
TRAEFIK_CTR="$(docker ps --format '{{.Names}} {{.Image}}' | awk 'tolower($2) ~ /traefik/ {print $1; exit}')"
TRAEFIK_NETWORK="" TRAEFIK_ENTRYPOINT="websecure" TRAEFIK_CERTRESOLVER="mytlschallenge"

if [ -z "${PROXY_MODE:-}" ]; then
  if [ -n "$TRAEFIK_CTR" ]; then
    PROXY_MODE="traefik"
  elif [ -n "$LISTENERS" ]; then
    PROXY_MODE="external"
  else
    PROXY_MODE="caddy"
  fi
fi

if [ "$PROXY_MODE" = "traefik" ]; then
  [ -n "$TRAEFIK_CTR" ] || fail "PROXY_MODE=traefik, mas nenhum container Traefik está rodando."
  echo "Traefik encontrado: container '$TRAEFIK_CTR'"
  TRAEFIK_NETWORK="$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{"\n"}}{{end}}' "$TRAEFIK_CTR" | grep -v '^$' | head -n1)"
  ARGS="$(docker inspect -f '{{json .Config.Cmd}} {{json .Args}}' "$TRAEFIK_CTR")"
  ep="$(grep -oE 'entrypoints\.[A-Za-z0-9_-]+\.address=:443' <<<"$ARGS" | head -n1 | cut -d. -f2 || true)"
  cr="$(grep -oE 'certificatesresolvers\.[A-Za-z0-9_-]+\.' <<<"$ARGS" | head -n1 | cut -d. -f2 || true)"
  if [ -n "$ep" ]; then TRAEFIK_ENTRYPOINT="$ep"; else warn "Entrypoint :443 não detectado; usando '$TRAEFIK_ENTRYPOINT'."; fi
  if [ -n "$cr" ]; then TRAEFIK_CERTRESOLVER="$cr"; else warn "Certresolver não detectado; usando '$TRAEFIK_CERTRESOLVER'."; fi
  echo "Rede: $TRAEFIK_NETWORK · entrypoint: $TRAEFIK_ENTRYPOINT · certresolver: $TRAEFIK_CERTRESOLVER"
elif [ "$PROXY_MODE" = "external" ]; then
  echo "Algo (que não é Traefik em Docker) já usa 80/443:"
  echo "$LISTENERS"
fi
echo "Modo escolhido: $PROXY_MODE"

case "$PROXY_MODE" in
  caddy)
    COMPOSE_FILE="docker-compose.yml:infra/docker-compose.prod.yml"
    SITE_ADDRESS="$DOMAIN"; HTTP_PORT="80"; HTTPS_PORT="443" ;;
  traefik)
    COMPOSE_FILE="docker-compose.yml:infra/docker-compose.prod.yml:infra/docker-compose.traefik.yml"
    SITE_ADDRESS=":80"; HTTP_PORT="127.0.0.1:8080"; HTTPS_PORT="127.0.0.1:8443" ;;
  external)
    COMPOSE_FILE="docker-compose.yml:infra/docker-compose.prod.yml"
    SITE_ADDRESS=":80"; HTTP_PORT="127.0.0.1:8080"; HTTPS_PORT="127.0.0.1:8443" ;;
  *) fail "PROXY_MODE inválido: $PROXY_MODE (use caddy, traefik ou external)" ;;
esac

# --- 5. .env de produção ----------------------------------------------------------------
ENV_FILE="$APP_DIR/.env"
if [ -f "$ENV_FILE" ]; then
  warn "$ENV_FILE já existe — mantido como está (apague-o à mão se quiser gerar de novo)."
else
  log "Gerando $ENV_FILE"
  PG_PASS="$(openssl rand -hex 24)"
  cat > "$ENV_FILE" <<EOF
# Gerado por bootstrap-vps.sh em $(date -Iseconds). Este arquivo só existe na VPS.
APP_ENV=production
LOG_LEVEL=INFO
SECRET_KEY=$(openssl rand -hex 48)
PUBLIC_URL=https://$DOMAIN

# Arquivos do compose usados nesta VPS (modo: $PROXY_MODE)
COMPOSE_FILE=$COMPOSE_FILE
# Versão no ar (atualizada automaticamente pelo deploy)
IMAGE_TAG=none

POSTGRES_USER=crm
POSTGRES_PASSWORD=$PG_PASS
POSTGRES_DB=crm
DATABASE_URL=postgresql+asyncpg://crm:$PG_PASS@postgres:5432/crm
REDIS_URL=redis://redis:6379/0

SESSION_TTL_HOURS=168
COOKIE_SECURE=
CORS_ORIGINS=
LOGIN_MAX_ATTEMPTS=10
LOGIN_WINDOW_SECONDS=900

# Proxy
CRM_DOMAIN=$DOMAIN
SITE_ADDRESS=$SITE_ADDRESS
HTTP_PORT=$HTTP_PORT
HTTPS_PORT=$HTTPS_PORT
TRAEFIK_NETWORK=$TRAEFIK_NETWORK
TRAEFIK_ENTRYPOINT=$TRAEFIK_ENTRYPOINT
TRAEFIK_CERTRESOLVER=$TRAEFIK_CERTRESOLVER

SENTRY_DSN=
ANTHROPIC_API_KEY=
GOOGLE_PLACES_API_KEY=
GOOGLE_OAUTH_CLIENT_ID=
GOOGLE_OAUTH_CLIENT_SECRET=
EVOLUTION_API_URL=
EVOLUTION_API_KEY=
ENCRYPTION_KEY=
EOF
  chown "$DEPLOY_USER:$DEPLOY_USER" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
fi

# --- 6. Resumo ---------------------------------------------------------------------------
HOST_IP="${HOST_IP:-$(hostname -I | awk '{print $1}')}"
SSH_PORT="${SSH_PORT:-$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}')}"
SSH_PORT="${SSH_PORT:-22}"
if [ "$SSH_PORT" = "22" ]; then HOST_ENTRY="$HOST_IP"; else HOST_ENTRY="[$HOST_IP]:$SSH_PORT"; fi
KNOWN_HOSTS="$(for f in /etc/ssh/ssh_host_ed25519_key.pub /etc/ssh/ssh_host_ecdsa_key.pub; do
  if [ -f "$f" ]; then echo "$HOST_ENTRY $(cut -d' ' -f1,2 "$f")"; fi; done)"

cat <<EOF

============================================================================
 VPS pronta. Agora cadastre no GitHub:
 Repositório → Settings → Environments → New environment: "production"
 (dentro dele, em "Environment secrets" / "Environment variables")
============================================================================

 SECRETS
   VPS_HOST          $HOST_IP
   VPS_PORT          $SSH_PORT
   VPS_USER          $DEPLOY_USER
   VPS_KNOWN_HOSTS   (as linhas abaixo, inteiras)
$KNOWN_HOSTS
   VPS_SSH_KEY       (o conteúdo inteiro do arquivo abaixo, incluindo BEGIN/END)
                     cat $KEY_FILE

 VARIABLES
   CRM_URL           https://$DOMAIN

 DNS: crie um registro A  $DOMAIN  →  $HOST_IP  (no painel do seu domínio)
EOF

case "$PROXY_MODE" in
  caddy)
    echo " Firewall: libere 80 e 443 (ex.: ufw allow 80,443/tcp) e no painel da Hostinger." ;;
  traefik)
    echo " Traefik: o domínio será atendido pelo Traefik existente ('$TRAEFIK_CTR')." ;;
  external)
    echo " Proxy externo: aponte $DOMAIN do seu Nginx/Apache para http://127.0.0.1:8080"
    echo " (com os headers Host e X-Forwarded-For). Exemplo em docs/deploy.md." ;;
esac

cat <<EOF

 Depois de copiar a chave privada para o GitHub, remova-a da VPS:
   shred -u $KEY_FILE
============================================================================
EOF
