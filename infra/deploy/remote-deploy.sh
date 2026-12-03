#!/usr/bin/env bash
# Executado NA VPS pelo GitHub Actions (workflow deploy.yml), dentro de /opt/crm-integradata.
#
#   bash infra/deploy/remote-deploy.sh <tag>
#
# Passos:
#   1. Carrega as imagens enviadas pelo Actions (.incoming/crm-images.tar.gz)
#   2. Faz backup do banco (se já estiver rodando)
#   3. Sobe a nova versão (a API aplica as migrações ao iniciar)
#   4. Espera a API responder /readyz; se não responder, volta para a versão anterior
#   5. Remove imagens antigas (mantém a atual e a anterior)
set -euo pipefail

TAG="${1:-}"
if [[ ! "$TAG" =~ ^[0-9a-f]{7,40}$ ]]; then
  echo "Uso: $0 <tag do commit>" >&2
  exit 2
fi

cd "$(dirname "$0")/../.."
APP_DIR="$(pwd)"
IMAGES="$APP_DIR/.incoming/crm-images.tar.gz"

log() { printf '\n\033[1;34m==>\033[0m %s\n' "$*"; }
fail() { printf '\n\033[1;31mERRO:\033[0m %s\n' "$*" >&2; exit 1; }

[ -f .env ] || fail ".env não encontrado em $APP_DIR. Rode o bootstrap-vps.sh primeiro."
[ -f "$IMAGES" ] || fail "Imagens não encontradas em $IMAGES."

# Lê só a variável IMAGE_TAG do .env (a versão no ar antes deste deploy).
PREV="$(grep -E '^IMAGE_TAG=' .env | tail -n1 | cut -d= -f2- || true)"
[ "$PREV" = "none" ] && PREV=""

set_tag() {
  if grep -qE '^IMAGE_TAG=' .env; then
    sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=$1/" .env
  else
    printf '\nIMAGE_TAG=%s\n' "$1" >> .env
  fi
}

api_ready() {
  docker compose exec -T api python -c \
    "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/readyz', timeout=3).status == 200 else 1)" \
    >/dev/null 2>&1
}

wait_ready() {
  # Até ~3 minutos: a primeira subida inclui criar o banco e rodar as migrações.
  for _ in $(seq 1 90); do
    if api_ready; then return 0; fi
    sleep 2
  done
  return 1
}

log "Carregando imagens ($TAG)"
gunzip -c "$IMAGES" | docker load
rm -f -- "$IMAGES"

RUNNING="$(docker compose ps --status running --services 2>/dev/null || true)"
if grep -qx postgres <<<"$RUNNING"; then
  log "Backup do banco antes do deploy"
  KEEP="${BACKUP_KEEP:-14}" bash infra/backup.sh
else
  log "Banco ainda não está rodando (primeiro deploy?) — backup pulado"
fi

log "Subindo a versão $TAG (anterior: ${PREV:-nenhuma})"
set_tag "$TAG"
docker compose up -d --no-build --remove-orphans

log "Aguardando a API ficar pronta (/readyz)"
if wait_ready; then
  log "Deploy OK — versão $TAG no ar"
  docker compose ps
else
  echo "A API não ficou pronta. Últimos logs:" >&2
  docker compose logs --tail=80 api >&2 || true
  if [ -n "$PREV" ]; then
    log "ROLLBACK para $PREV"
    # Atenção: o código volta, mas migrações já aplicadas continuam no banco.
    # Por isso as migrações devem ser compatíveis com a versão anterior (e há backup).
    set_tag "$PREV"
    docker compose up -d --no-build --remove-orphans
    if wait_ready; then
      echo "Rollback concluído: $PREV no ar." >&2
    else
      echo "Rollback também falhou! Verifique: docker compose logs api" >&2
    fi
  fi
  fail "Deploy de $TAG falhou."
fi

log "Conferindo o backup automático diário (cron)"
# Idempotente: só adiciona a linha se ainda não existir. BACKUP_CRON=off desliga.
CRON_LINE="30 3 * * * cd $APP_DIR && ./infra/backup.sh >> /var/log/crm-backup.log 2>&1"
if [ "${BACKUP_CRON:-on}" != "off" ] && command -v crontab >/dev/null 2>&1; then
  if ! crontab -l 2>/dev/null | grep -Fq "infra/backup.sh"; then
    (crontab -l 2>/dev/null || true; echo "$CRON_LINE") | crontab -
    echo "Cron de backup instalado (todo dia às 03:30)."
  else
    echo "Cron de backup já existe."
  fi
fi

log "Limpando imagens antigas (mantém $TAG e ${PREV:-—})"
for repo in integradata-crm/api integradata-crm/web; do
  docker image ls "$repo" --format '{{.Tag}}' | while read -r t; do
    if [ "$t" != "$TAG" ] && [ "$t" != "$PREV" ]; then
      docker image rm "$repo:$t" >/dev/null 2>&1 || true
    fi
  done
done
docker image prune -f >/dev/null
