# Installation Guide — OmniMed-RAG Research Prototype

> **Medical Safety Disclaimer:** OmniMed-RAG is for preliminary consumer-health information only. It does **not** diagnose patients, prescribe treatment, or replace licensed medical professionals.

## Prerequisites

- **Python** 3.11+ (tested on Python 3.12.10)
- **Node.js** 20+ or 22 LTS + npm (tested on Node v22.24.0 / npm 10.9.9)
- **Git**
- Optional: **Docker & Docker Compose** (for PostgreSQL + Nginx multi-container deployment)

## 1. Clone and Configure Environment

```bash
git clone <your-repo-url> OmniMed-RAG-AI
cd OmniMed-RAG-AI
cp .env.example .env
```

Edit `.env` to set a strong `SECRET_KEY` before staging or production use:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 2. Backend Setup (Windows PowerShell)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Build lexical & dense indexes and disjoint benchmark fixtures
.\.venv\Scripts\python.exe scripts\build_bm25_index.py
.\.venv\Scripts\python.exe scripts\build_faiss_index.py
.\.venv\Scripts\python.exe scripts\generate_benchmark_data.py
.\.venv\Scripts\python.exe scripts\train_residual_adapter.py

# Run Django migrations (use --fake-initial only when attaching to an existing omnimed.db)
.\.venv\Scripts\python.exe manage.py migrate

# Start Django backend on http://127.0.0.1:8000
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

> **Windows Smart App Control note:** Always invoke `python -m pip`, `python -m pytest`, and `python manage.py runserver` directly if newly generated `.exe` wrappers are blocked. The offline dense encoder uses pure NumPy SVD (avoiding unsigned `sklearn` `.pyd` DLL issues), and FAISS automatically falls back to exact NumPy inner-product search if `faiss-cpu` native DLLs are blocked by OS policy.

### Optional Full Hugging Face / GPU / PostgreSQL Extras

```bash
pip install -r backend/requirements-ml.txt
# Set ENABLE_HF_MODELS=true in .env after installing optional ML weights
```

## 3. Frontend Setup

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

## 4. Verify Installation

- API health check: `http://127.0.0.1:8000/api/health`
- Django Admin panel: `http://127.0.0.1:8000/admin/` (after `python manage.py createsuperuser`)
- Backend tests: `python -m pytest -v` (inside `backend/`)
- Frontend tests: `npm test` (inside `frontend/`)
- Frontend build: `npm run build` (inside `frontend/`)
