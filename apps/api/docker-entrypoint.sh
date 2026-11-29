#!/bin/sh
# Roda as migrações antes de subir a API (só quando RUN_MIGRATIONS=1, ou seja,
# no serviço "api"; o worker não migra).
set -e

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "Aplicando migrações (alembic upgrade head)..."
  alembic upgrade head
fi

exec "$@"
