#!/usr/bin/env sh
set -eu

if [ "${SKIP_MIGRATIONS:-false}" = "true" ]; then
  echo "Skipping Alembic migrations (SKIP_MIGRATIONS=true)."
elif [ -n "${MIGRATION_DATABASE_URL:-}" ]; then
  echo "Running Alembic migrations using MIGRATION_DATABASE_URL..."
  DATABASE_URL="$MIGRATION_DATABASE_URL" alembic upgrade head
else
  echo "Running Alembic migrations..."
  alembic upgrade head
fi

echo "Starting Vorzon Docs API..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
