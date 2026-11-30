#!/usr/bin/env bash
# Backup do Postgres com rotação. Uso (na raiz do repositório):
#   ./infra/backup.sh            # mantém os últimos 14 backups
#   KEEP=30 ./infra/backup.sh
# Restaurar:
#   gunzip -c infra/backups/crm-AAAAMMDD-HHMMSS.sql.gz | \
#     docker compose exec -T postgres psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"
# (Versão completa, com cópia para fora da VPS, vem na Fase 5.)
set -euo pipefail

cd "$(dirname "$0")/.."
set -a
# shellcheck disable=SC1091
[ -f .env ] && . ./.env
set +a

KEEP="${KEEP:-14}"
DIR="infra/backups"
mkdir -p "$DIR"
FILE="$DIR/crm-$(date +%Y%m%d-%H%M%S).sql.gz"

docker compose exec -T postgres \
  pg_dump -U "${POSTGRES_USER:-crm}" -d "${POSTGRES_DB:-crm}" --no-owner | gzip > "$FILE"
echo "Backup criado: $FILE"

# Rotação: remove só arquivos crm-*.sql.gz dentro de infra/backups além dos $KEEP mais novos.
# O nome tem a data (crm-AAAAMMDD-HHMMSS), então a ordem alfabética é a cronológica.
find "$DIR" -maxdepth 1 -name 'crm-*.sql.gz' -type f \
  | sort -r \
  | tail -n +"$((KEEP + 1))" \
  | while IFS= read -r old; do
      rm -f -- "$old"
      echo "Removido backup antigo: $old"
    done
