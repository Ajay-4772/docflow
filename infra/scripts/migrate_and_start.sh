#!/usr/bin/env sh
set -eu

echo "Running Alembic migrations..."
alembic upgrade head

echo "Starting DocuFlow API..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
