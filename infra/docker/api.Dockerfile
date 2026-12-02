FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY apps/api/pyproject.toml /app/pyproject.toml
RUN pip install --upgrade pip && pip install .

COPY apps/api /app
COPY infra/scripts/migrate_and_start.sh /app/migrate_and_start.sh
RUN sed -i 's/\r$//' /app/migrate_and_start.sh && chmod +x /app/migrate_and_start.sh

RUN useradd --create-home --shell /bin/bash appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["sh", "/app/migrate_and_start.sh"]
