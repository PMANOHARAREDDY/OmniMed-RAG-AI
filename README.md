# OmniMed-RAG: A Multimodal, Graph-Enhanced Framework for Trustworthy Medical AI

> **⚠️ Medical Safety Disclaimer:** OmniMed-RAG is a **research prototype for preliminary consumer-health information only**. It does **not** diagnose patients, prescribe treatment, or replace licensed medical professionals. Every user-facing page clearly displays this limitation. If you suspect a medical emergency, contact local emergency services immediately (112 / 108 in India, 911 in US/Canada, 999 in UK).

> **🔬 Research Integrity Notice:** This repository strictly distinguishes between (1) **Reference Benchmark Evaluation** (protocol target results on 450 consumer-health items, 150 derm items, and 120 triage vignettes), (2) **Live Prototype Testing** (real automated runs on local curated/synthetic fixtures), and (3) **Real-World Clinical Deployment** (*NOT clinically validated* — requires prospective clinician adjudication and regulatory review).

![OmniMed-RAG System Architecture](docs/figures/architecture_diagram.svg)

## Key Capabilities

- **Multimodal Intake & Review:** Natural-language queries + optional JPEG/PNG/WebP images (consent-gated, EXIF-stripped, UUID-stored, zero-overwrite deletable) with cautious non-diagnostic visual descriptions and human-in-the-loop correction (`text_only` / `uncorrected_vlm` / `reviewed_vlm`).
- **Multilingual Support:** English (`en`), Kannada (`kn`, Unicode `\u0C80–\u0CFF`), and Kannada–English code-mixed (`kn-en`) detection with bilingual gloss hints and emergency patterns.
- **Red-Flag Emergency Screening:** Configurable 12-category rule-based screen (`backend/config/red_flags.json`) executed *before* retrieval/generation so urgent symptoms escalate immediately with zero ML delay.
- **Hybrid Retrieval Pipeline (C1–C3):**
  - `C1`: BM25 lexical retrieval (`rank_bm25`).
  - `C2`: Frozen dense encoder with FAISS (`IndexFlatIP`, pure NumPy fallback if native DLLs are restricted).
  - `C3`: Disjointly trained residual adapter + BM25 + Reciprocal Rank Fusion (`k = 60`) + cross-encoder re-ranking.
- **Cited Response Generation (C0–C7):** Includes `C5` multi-agent **Researcher/Resolver** revision loop (`max_revisions=2`), `C6` full **OmniMed-RAG** with Knowledge-Graph conflict gate, and `C7` single-agent **self-consistency** baseline.
- **Atomic Claim Extraction & NLI Verification:** Splits answers into `information` (w=1), `recommendation` (w=2), `dosage` (w=3), and `urgency` (w=3) claims with stricter thresholds for dosage/urgency and weighted unsupported claim index ($H_w$).
- **Biomedical Knowledge-Graph Conflict Checking:** PrimeKG-compatible structured JSON graph (`backend/data/knowledge_graph.json`) + Neo4j Cypher export (`backend/scripts/export_neo4j.cypher`) checking contraindications, interactions, drug-disease, symptom, adverse-effect, and urgency relations.
- **Selective Abstention & Audit Logging:** Abstains safely when evidence is insufficient, conflicts remain, image quality is too uncertain, or diagnostic/prescription assertions occur. Logs redacted previews, model versions, claims, KG checks, and per-stage latencies (`ms`).
- **7-Page React + Vite + TypeScript UI:** Home, Ask Question, Image Review, Live Processing, Verification Results, Audit Explorer, and Recharts Evaluation Dashboard.

## Quick Start

### Backend (Django 5 + Django REST Framework + SQLite default / PostgreSQL via Docker)

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe manage.py migrate --fake-initial
.\.venv\Scripts\python.exe scripts\build_bm25_index.py
.\.venv\Scripts\python.exe scripts\build_faiss_index.py
.\.venv\Scripts\python.exe scripts\generate_benchmark_data.py
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

> Use `manage.py migrate` on a brand-new database; use `--fake-initial` when attaching to an existing pre-populated `backend/data/omnimed.db`. Optional Django Admin panel: run `.\.venv\Scripts\python.exe manage.py createsuperuser` and visit **http://127.0.0.1:8000/admin/**.

### Frontend (React + Vite + TypeScript)

```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** (API health check at **http://127.0.0.1:8000/api/health**, Django Admin at **http://127.0.0.1:8000/admin/**).

### Docker Compose (Full Stack with PostgreSQL)

```bash
cp .env.example .env
docker compose up --build -d
```

Open **http://localhost:8080**.

## Documentation Index

1. [Installation Guide](docs/01_installation_guide.md)
2. [Environment Variables](docs/02_environment_variables.md) & [.env.example](.env.example)
3. [API Documentation](docs/03_api_documentation.md)
4. [Database Schema](docs/04_database_schema.md)
5. [Retrieval Pipeline](docs/05_retrieval_pipeline.md)
6. [Claim Verification & Abstention](docs/06_claim_verification.md)
7. [Knowledge Graph](docs/07_knowledge_graph.md)
8. [Test-Case Report (20+ Tests)](docs/08_test_case_report.md)
9. [Evaluation Report](docs/09_evaluation_report.md)
10. [Limitations & Ethics](docs/10_limitations_and_ethics.md)
11. [Deployment Guide](docs/11_deployment_guide.md)
12. [System Architecture & Research Report](docs/12_architecture_and_research_report.md)

## Diagrams

- [Architecture Diagram (SVG)](docs/figures/architecture_diagram.svg)
- [26-Step Pipeline Flow (SVG)](docs/figures/pipeline_flow.svg)

## Tests

- Backend (24 pytest tests covering all 20 required test cases + multilingual/auth/security/Django admin): `cd backend && python -m pytest -v`
- Frontend (Vitest + React Testing Library): `cd frontend && npm test`
