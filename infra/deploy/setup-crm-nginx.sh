#!/usr/bin/env bash
# Configura o domínio do CRM no nginx compartilhado da VPS (container clinicmedia_nginx).
# Mesmo padrão do setup-site-nginx.sh do site institucional.
#
# Uso (como root na VPS):
#   bash setup-crm-nginx.sh http                                 # 1) bloco HTTP (validação Let's Encrypt)
#   EMAIL=voce@exemplo.com bash setup-crm-nginx.sh cert          # 2) emite o certificado
#   bash setup-crm-nginx.sh https                                # 3) bloco final HTTPS + redirect
#   bash setup-crm-nginx.sh remove                               # remove o bloco do CRM
#
# Variáveis opcionais: DOMAIN (padrão crm.integradata.app.br), UPSTREAM, CONF, NGINX, LE_CONF, LE_WWW
#
# Segurança: faz backup do nginx.conf, valida com `nginx -t` e restaura o backup se falhar.
# O arquivo é reescrito no mesmo inode (cat >), mantendo o bind mount do container.
set -euo pipefail

DOMAIN="${DOMAIN:-crm.integradata.app.br}"
UPSTREAM="${UPSTREAM:-integradata-crm}"          # = PROXY_ALIAS do .env do CRM
CONF="${CONF:-/root/clinicmedia/nginx.conf}"
NGINX="${NGINX:-clinicmedia_nginx}"
LE_CONF="${LE_CONF:-/opt/integradata-automation/certbot/conf}"
LE_WWW="${LE_WWW:-/opt/integradata-automation/certbot/www}"
BEGIN_MARK="# BEGIN integradata-crm"
END_MARK="# END integradata-crm"

[[ "$DOMAIN" =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]] || { echo "DOMAIN inválido: $DOMAIN"; exit 1; }
[[ "$UPSTREAM" =~ ^[A-Za-z0-9_.-]+$ ]] || { echo "UPSTREAM inválido: $UPSTREAM"; exit 1; }

proxy_locations() {
  # "resolver" + variável: o nginx resolve o nome a cada requisição. Se o CRM estiver
  # parado ou sendo recriado, o nginx NÃO cai (os outros sites seguem no ar).
  cat <<EOF
    client_max_body_size 25m;   # importação de CSV e anexos

    location /mcp {
        resolver 127.0.0.11 valid=10s ipv6=off;
        set \$integradata_crm http://${UPSTREAM}:80;
        proxy_pass \$integradata_crm;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        # MCP usa streaming (SSE): sem buffer e com timeout longo
        proxy_buffering off;
        proxy_read_timeout 3600s;
    }

    # Upload de imagens e vídeos dos anúncios (vídeo até MEDIA_VIDEO_MAX_MB no .env).
    location = /api/v1/marketing/media {
        client_max_body_size 120m;
        proxy_request_buffering off;
        resolver 127.0.0.11 valid=10s ipv6=off;
        set \$integradata_crm http://${UPSTREAM}:80;
        proxy_pass \$integradata_crm;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 300s;
    }

    location / {
        resolver 127.0.0.11 valid=10s ipv6=off;
        set \$integradata_crm http://${UPSTREAM}:80;
        proxy_pass \$integradata_crm;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 120s;
    }
EOF
}

block_http() {
  cat <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name ${DOMAIN};

    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
    }

$(proxy_locations)
}
EOF
}

block_https() {
  cat <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name ${DOMAIN};

    location /.well-known/acme-challenge/ {
        root /var/www/certbot;
    }

    location / {
        return 301 https://\$host\$request_uri;
    }
}

server {
    listen 443 ssl;
    listen [::]:443 ssl;
    server_name ${DOMAIN};

    ssl_certificate     /etc/letsencrypt/live/${DOMAIN}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/${DOMAIN}/privkey.pem;

    add_header Strict-Transport-Security "max-age=31536000" always;

$(proxy_locations)
}
EOF
}

apply_block() {
  local block="$1"
  local backup clean tmp last
  backup="${CONF}.bak.$(date +%Y%m%d%H%M%S)"
  clean="$(mktemp)"
  tmp="$(mktemp)"
  cp -p "$CONF" "$backup"
  echo "Backup: $backup"

  # Remove a versão anterior do bloco (idempotente).
  awk -v b="$BEGIN_MARK" -v e="$END_MARK" '$0==b{skip=1} !skip{print} $0==e{skip=0}' "$CONF" > "$clean"

  if [ -n "$block" ]; then
    # Insere antes do último "}" da coluna 0 (fechamento do bloco http).
    last="$(grep -n '^}[[:space:]]*$' "$clean" | tail -1 | cut -d: -f1 || true)"
    if [ -z "$last" ]; then
      echo "ERRO: não encontrei o fechamento do bloco http em $CONF"
      rm -f "$clean" "$tmp"
      exit 1
    fi
    {
      head -n $((last - 1)) "$clean"
      echo "$BEGIN_MARK"
      echo "$block"
      echo "$END_MARK"
      tail -n +"$last" "$clean"
    } > "$tmp"
  else
    cp "$clean" "$tmp"
  fi

  cat "$tmp" > "$CONF"
  rm -f "$clean" "$tmp"

  if docker exec "$NGINX" nginx -t; then
    docker exec "$NGINX" nginx -s reload
    echo "OK: nginx recarregado."
  else
    echo "ERRO: configuração inválida. Restaurando backup..."
    cat "$backup" > "$CONF"
    if docker exec "$NGINX" nginx -t; then docker exec "$NGINX" nginx -s reload; fi
    exit 1
  fi
}

case "${1:-}" in
  http) apply_block "$(block_http)" ;;
  https)
    if [ ! -f "${LE_CONF}/live/${DOMAIN}/fullchain.pem" ]; then
      echo "ERRO: certificado não encontrado em ${LE_CONF}/live/${DOMAIN}. Rode o passo 'cert' antes."
      exit 1
    fi
    apply_block "$(block_https)" ;;
  remove) apply_block "" ;;
  cert)
    : "${EMAIL:?Informe o e-mail: EMAIL=voce@exemplo.com bash $0 cert}"
    docker run --rm \
      -v "${LE_CONF}:/etc/letsencrypt" \
      -v "${LE_WWW}:/var/www/certbot" \
      certbot/certbot certonly --webroot -w /var/www/certbot \
      -d "$DOMAIN" --email "$EMAIL" --agree-tos --no-eff-email --non-interactive
    ;;
  *) echo "Uso: $0 http | cert | https | remove"; exit 1 ;;
esac
