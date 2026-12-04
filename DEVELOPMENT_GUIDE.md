# Development Guide

## Prerequisites
- Docker Desktop (with Docker Compose v2+)
- Node.js 22+ (tested on v24.19.0) and npm
- Python 3.11+ (Docker containers pin `python:3.11-slim` for PaddleOCR compatibility; local venv tested on Python 3.13.14)
- Git

## Monorepo Structure
```text
vorzon-docs/
├── apps/
│   ├── web/         # Next.js 15 App Router + TypeScript + Tailwind CSS
│   └── api/         # FastAPI modular monolith + Celery workers + Alembic
├── benchmarks/      # Labelled invoice fixtures and OCR/LLM benchmark scripts
├── docs/            # ADRs and Risk Register
└── infra/           # Docker Compose, Dockerfiles, CI, backup/restore scripts
```

## Running Locally with Docker Compose
1. Copy `.env.example` to `.env` if you need custom local overrides.
2. Start all services (`postgres`, `redis`, `minio`, `minio-init`, `api`, `worker`, `web`):
   ```bash
   docker compose -f infra/docker/docker-compose.yml up --build
   ```
3. Verify endpoints:
   - Frontend: `http://localhost:3000`
   - API Liveness: `http://localhost:8000/api/v1/health`
   - API Readiness (Postgres + Redis + MinIO): `http://localhost:8000/api/v1/ready`
   - MinIO Console: `http://localhost:9001`

## Running Checks Without Docker
### Backend (`apps/api`)
```bash
cd apps/api
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\mypy.exe app
.\.venv\Scripts\pytest.exe -v
```

### Frontend (`apps/web`)
```bash
cd apps/web
npm run typecheck
npm run lint
npm run build
```
