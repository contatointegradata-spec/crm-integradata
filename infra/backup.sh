#!/usr/bin/env bash
# Backup do Postgres com rotação. Uso (na raiz do repositório):
#   ./infra/backup.sh            # mantém os últimos 14 backups
#   KEEP=30 ./infra/backup.sh
# Restaurar:
#   gunzip -c infra/backups/crm-AAAAMMDD-HHMMSS.sql.gz | \
#     docker compose exec -T postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"
# Cópia para fora da VPS (opcional): instale o rclone, configure um remoto
# (`rclone config`, ex.: Google Drive) e defina no .env BACKUP_RCLONE_REMOTE=gdrive:crm-backups.
set -euo pipefail

cd "$(dirname "$0")/.."
set -a
# shellcheck disable=SC1091
[ -f .env ] && . ./.env
set +a

KEEP="${KEEP:-${BACKUP_KEEP:-14}}"
DIR="infra/backups"
mkdir -p "$DIR"
FILE="$DIR/crm-$(date +%Y%m%d-%H%M%S).sql.gz"

docker compose exec -T postgres \
  pg_dump -U "${POSTGRES_USER:-crm}" -d "${POSTGRES_DB:-crm}" --no-owner | gzip > "$FILE"
echo "Backup criado: $FILE"

# Confere que o arquivo não está vazio/corrompido antes de confiar nele.
gzip -t "$FILE" || { echo "ERRO: backup corrompido: $FILE" >&2; exit 1; }

if [ -n "${BACKUP_RCLONE_REMOTE:-}" ]; then
  if command -v rclone >/dev/null 2>&1; then
    rclone copy "$FILE" "$BACKUP_RCLONE_REMOTE" && echo "Cópia externa enviada: $BACKUP_RCLONE_REMOTE"
  else
    echo "AVISO: BACKUP_RCLONE_REMOTE definido, mas o rclone não está instalado." >&2
  fi
fi

# Rotação: remove só arquivos crm-*.sql.gz dentro de infra/backups além dos $KEEP mais novos.
# O nome tem a data (crm-AAAAMMDD-HHMMSS), então a ordem alfabética é a cronológica.
find "$DIR" -maxdepth 1 -name 'crm-*.sql.gz' -type f \
  | sort -r \
  | tail -n +"$((KEEP + 1))" \
  | while IFS= read -r old; do
      rm -f -- "$old"
      echo "Removido backup antigo: $old"
    done
