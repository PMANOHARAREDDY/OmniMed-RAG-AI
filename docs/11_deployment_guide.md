# Deployment Guide — OmniMed-RAG Prototype

## Option A: Local Development (Zero Docker)

See [01_installation_guide.md](01_installation_guide.md) to run FastAPI (`uvicorn`) on `:8000` and Vite React dev server on `:5173`.

## Option B: Docker Compose (PostgreSQL + FastAPI + Nginx Frontend)

1. Copy environment config and configure secure random secrets:
   ```bash
   cp .env.example .env
   # Set strong SECRET_KEY and POSTGRES_PASSWORD in .env
   ```
2. Build and launch all three services:
   ```bash
   docker compose up --build -d
   ```
3. Verify health:
   - Frontend: `http://localhost:8080`
   - Backend API health: `http://localhost:8000/api/health`
   - OpenAPI Docs: `http://localhost:8000/docs`
4. Inspect logs or stop:
   ```bash
   docker compose logs -f backend
   docker compose down
   ```

## Hardening Checklist Before Any Staging / Shared Research Deployment

- Replace default `SECRET_KEY` and `POSTGRES_PASSWORD` with secrets injected from a vault/CI manager.
- Serve exclusively over **HTTPS/TLS** via reverse proxy (Caddy/Nginx/ALB).
- Replace in-memory rate limiting (`InMemoryRateLimiter`) with a Redis-backed limiter across multiple Uvicorn/Gunicorn workers.
- Configure scheduled cleanup job for `purge_expired_images()` and encrypted object storage (S3/GCS with lifecycle expiry) if scaling beyond local volumes.
- Restrict `CORS_ORIGINS` strictly to your hosted frontend origin.
- Disable anonymous query logging if handling IRB-governed human-subject research data; require authentication and obtain formal IRB approval + ethics consent first.
- Keep `X-OmniMed-Safety-Notice` header and persistent UI safety disclaimers enabled at all times.
