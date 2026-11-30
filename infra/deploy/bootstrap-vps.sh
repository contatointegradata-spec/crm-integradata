#!/usr/bin/env bash
# Preparação ÚNICA da VPS para receber o CRM via GitHub Actions.
# Rodar como root na VPS:
#
#   bash bootstrap-vps.sh crm.integradata.app.br
#
# Pode ser executado de novo sem estragar nada (não sobrescreve .env nem chaves existentes).
#
# O que faz:
#   1. Confere Docker e Docker Compose
#   2. Cria a pasta /opt/crm-integradata (e, se DEPLOY_USER não for root, o usuário de deploy)
#   3. Chave SSH do GitHub Actions: com root, reaproveita a que você já usa nos outros projetos
#   4. Detecta quem ocupa as portas 80/443 e escolhe o modo:
#        nginx    -> nginx em container (ex.: clinicmedia_nginx) + rede compartilhada
#        traefik  -> Traefik em container (ex.: template do n8n)
#        external -> nginx/apache instalado direto no host
#        caddy    -> portas livres; o Caddy do CRM assume 80/443
#   5. Gera o .env de produção com senhas aleatórias
#   6. Mostra o que cadastrar no GitHub e os próximos passos
#
# Variáveis opcionais: PROXY_MODE, PROXY_NETWORK, DEPLOY_USER (padrão root), APP_DIR, SSH_PORT, HOST_IP
set -euo pipefail
# Atenção: com pipefail, evite `| head`, `| grep -q` e `awk ...; exit` (SIGPIPE = exit 141).

DOMAIN="${1:-}"
DEPLOY_USER="${DEPLOY_USER:-root}"
APP_DIR="${APP_DIR:-/opt/crm-integradata}"
PROXY_ALIAS="integradata-crm"

log() { printf '\n\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33mAVISO:\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31mERRO:\033[0m %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || fail "Rode como root."
[[ "$DOMAIN" =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || fail "Uso: bash $0 crm.integradata.app.br"

# --- 1. Docker ---------------------------------------------------------------------
log "Conferindo Docker"
command -v docker >/dev/null || fail "Docker não encontrado."
docker compose version >/dev/null 2>&1 || fail "Plugin 'docker compose' não encontrado (apt install docker-compose-plugin)."
docker compose version

# --- 2. Usuário e pasta --------------------------------------------------------------
log "Pasta $APP_DIR (usuário de deploy: $DEPLOY_USER)"
if [ "$DEPLOY_USER" != "root" ]; then
  if ! id "$DEPLOY_USER" >/dev/null 2>&1; then
    useradd --create-home --shell /bin/bash "$DEPLOY_USER"
    echo "Usuário $DEPLOY_USER criado."
  fi
  usermod -aG docker "$DEPLOY_USER"
fi
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" -m 750 \
  "$APP_DIR" "$APP_DIR/.incoming" "$APP_DIR/infra" "$APP_DIR/infra/backups"

# --- 3. Chave SSH do GitHub Actions ---------------------------------------------------
KEY_FILE=""
if [ "$DEPLOY_USER" = "root" ]; then
  log "Chave SSH: usando root (mesmo padrão dos outros projetos)"
  echo "Reaproveite no GitHub a mesma VPS_SSH_KEY dos outros repositórios"
  echo "(ex.: o conteúdo de /root/.ssh/github_actions_site)."
else
  log "Chave SSH exclusiva para $DEPLOY_USER"
  KEY_FILE="/root/crm-github-actions-key"
  if [ ! -f "$KEY_FILE" ]; then
    ssh-keygen -t ed25519 -N "" -C "github-actions-crm-integradata" -f "$KEY_FILE" >/dev/null
  fi
  SSH_DIR="/home/$DEPLOY_USER/.ssh"
  install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" -m 700 "$SSH_DIR"
  touch "$SSH_DIR/authorized_keys"
  PUB="$(cat "$KEY_FILE.pub")"
  grep -qF "$PUB" "$SSH_DIR/authorized_keys" || echo "$PUB" >> "$SSH_DIR/authorized_keys"
  chown "$DEPLOY_USER:$DEPLOY_USER" "$SSH_DIR/authorized_keys"
  chmod 600 "$SSH_DIR/authorized_keys"
fi

# --- 4. Quem está nas portas 80/443? ---------------------------------------------------
log "Detectando proxy existente nas portas 80/443"
LISTENERS="$(ss -ltnpH '( sport = :80 or sport = :443 )' 2>/dev/null || true)"
PORT_CTR="$(docker ps --filter publish=443 --format '{{.Names}} {{.Image}}' | awk 'NR==1')"
NGINX_CTR="$(awk 'tolower($2) ~ /nginx/ {print $1}' <<<"$PORT_CTR")"
TRAEFIK_CTR="$(docker ps --format '{{.Names}} {{.Image}}' | awk 'tolower($2) ~ /traefik/ && !f {print $1; f=1}')"
TRAEFIK_NETWORK="" TRAEFIK_ENTRYPOINT="websecure" TRAEFIK_CERTRESOLVER="mytlschallenge"

if [ -z "${PROXY_MODE:-}" ]; then
  if [ -n "$NGINX_CTR" ]; then PROXY_MODE="nginx"
  elif [ -n "$TRAEFIK_CTR" ]; then PROXY_MODE="traefik"
  elif [ -n "$LISTENERS" ]; then PROXY_MODE="external"
  else PROXY_MODE="caddy"
  fi
fi

ctr_networks() {
  docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{"\n"}}{{end}}' "$1" | grep -v '^$'
}

case "$PROXY_MODE" in
  nginx)
    [ -n "$NGINX_CTR" ] || fail "PROXY_MODE=nginx, mas nenhum container nginx publica a porta 443."
    echo "nginx encontrado: container '$NGINX_CTR'"
    if [ -z "${PROXY_NETWORK:-}" ]; then
      NETS="$(ctr_networks "$NGINX_CTR")"
      if grep -qx integradata_proxy <<<"$NETS"; then
        PROXY_NETWORK="integradata_proxy"
      else
        PROXY_NETWORK="$(head -n1 <<<"$NETS")"
      fi
    fi
    echo "Rede compartilhada: $PROXY_NETWORK · apelido do CRM: $PROXY_ALIAS"
    ;;
  traefik)
    [ -n "$TRAEFIK_CTR" ] || fail "PROXY_MODE=traefik, mas nenhum container Traefik está rodando."
    echo "Traefik encontrado: container '$TRAEFIK_CTR'"
    TRAEFIK_NETWORK="$(ctr_networks "$TRAEFIK_CTR" | awk 'NR==1')"
    ARGS="$(docker inspect -f '{{json .Config.Cmd}} {{json .Args}}' "$TRAEFIK_CTR")"
    ep="$(grep -oE 'entrypoints\.[A-Za-z0-9_-]+\.address=:443' <<<"$ARGS" | awk 'NR==1' | cut -d. -f2 || true)"
    cr="$(grep -oE 'certificatesresolvers\.[A-Za-z0-9_-]+\.' <<<"$ARGS" | awk 'NR==1' | cut -d. -f2 || true)"
    if [ -n "$ep" ]; then TRAEFIK_ENTRYPOINT="$ep"; else warn "Entrypoint :443 não detectado; usando '$TRAEFIK_ENTRYPOINT'."; fi
    if [ -n "$cr" ]; then TRAEFIK_CERTRESOLVER="$cr"; else warn "Certresolver não detectado; usando '$TRAEFIK_CERTRESOLVER'."; fi
    ;;
  external)
    echo "Algo instalado no host já usa 80/443:"
    echo "$LISTENERS"
    ;;
  caddy) ;;
  *) fail "PROXY_MODE inválido: $PROXY_MODE (use nginx, traefik, external ou caddy)" ;;
esac
echo "Modo escolhido: $PROXY_MODE"

BASE_FILES="docker-compose.yml:infra/docker-compose.prod.yml"
case "$PROXY_MODE" in
  caddy)   COMPOSE_FILE="$BASE_FILES";                                  SITE_ADDRESS="$DOMAIN"; HTTP_PORT="80";             HTTPS_PORT="443" ;;
  nginx)   COMPOSE_FILE="$BASE_FILES:infra/docker-compose.nginx.yml";   SITE_ADDRESS=":80";     HTTP_PORT="127.0.0.1:8080"; HTTPS_PORT="127.0.0.1:8443" ;;
  traefik) COMPOSE_FILE="$BASE_FILES:infra/docker-compose.traefik.yml"; SITE_ADDRESS=":80";     HTTP_PORT="127.0.0.1:8080"; HTTPS_PORT="127.0.0.1:8443" ;;
  external) COMPOSE_FILE="$BASE_FILES";                                 SITE_ADDRESS=":80";     HTTP_PORT="127.0.0.1:8080"; HTTPS_PORT="127.0.0.1:8443" ;;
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
PROXY_NETWORK=${PROXY_NETWORK:-}
PROXY_ALIAS=$PROXY_ALIAS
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
SSH_PORT="${SSH_PORT:-$(sshd -T 2>/dev/null | awk '/^port / && !f {print $2; f=1}')}"
SSH_PORT="${SSH_PORT:-22}"
if [ "$SSH_PORT" = "22" ]; then HOST_ENTRY="$HOST_IP"; else HOST_ENTRY="[$HOST_IP]:$SSH_PORT"; fi
KNOWN_HOSTS="$(for f in /etc/ssh/ssh_host_ed25519_key.pub /etc/ssh/ssh_host_ecdsa_key.pub; do
  if [ -f "$f" ]; then echo "$HOST_ENTRY $(cut -d' ' -f1,2 "$f")"; fi; done)"
if [ -n "$KEY_FILE" ]; then KEY_HINT="cat $KEY_FILE"; else KEY_HINT="a mesma dos outros projetos (ex.: cat /root/.ssh/github_actions_site)"; fi

cat <<EOF

============================================================================
 VPS pronta. No GitHub do CRM: Settings → Secrets and variables → Actions
============================================================================

 SECRETS
   VPS_HOST          $HOST_IP
   VPS_USER          $DEPLOY_USER
   VPS_SSH_KEY       $KEY_HINT
   VPS_PORT          $SSH_PORT   (opcional se for 22)
   VPS_KNOWN_HOSTS   (opcional, recomendado — fixa a identidade da VPS)
$KNOWN_HOSTS

 VARIABLES
   CRM_URL           https://$DOMAIN
EOF

case "$PROXY_MODE" in
  nginx)
    cat <<EOF

 PRÓXIMO PASSO (domínio + HTTPS no nginx '$NGINX_CTR'):
   bash infra/deploy/setup-crm-nginx.sh http
   EMAIL=voce@exemplo.com bash infra/deploy/setup-crm-nginx.sh cert
   bash infra/deploy/setup-crm-nginx.sh https
   (rode em $APP_DIR depois do primeiro deploy, ou copie o script antes)
EOF
    ;;
  caddy)
    echo " Firewall: libere 80 e 443 (ex.: ufw allow 80,443/tcp) e no painel da Hostinger." ;;
  traefik)
    echo " Traefik: o domínio será atendido pelo Traefik existente ('$TRAEFIK_CTR')." ;;
  external)
    echo " Proxy no host: aponte $DOMAIN para http://127.0.0.1:8080 (exemplo em docs/deploy.md)." ;;
esac

if [ -n "$KEY_FILE" ]; then
  echo
  echo " Depois de copiar a chave privada para o GitHub: shred -u $KEY_FILE"
fi
echo "============================================================================"
