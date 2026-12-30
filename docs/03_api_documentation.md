# API Documentation — OmniMed-RAG Backend

Interactive OpenAPI / Swagger UI is served live at `http://127.0.0.1:8000/docs` (ReDoc at `/redoc`).

Every API response includes the safety header:
`X-OmniMed-Safety-Notice: Preliminary-Info-Only-Not-Medical-Diagnosis`.

## Health & Metadata

- **`GET /api/health`** — Service status, corpus size, FAISS active flag, KG node/edge counts, model versions, safety disclaimer.
- **`GET /`** — Root metadata linking to `/docs` and `/api/health`.

## Authentication (`/api/auth`)

- **`POST /api/auth/register`** — Register `user` or `researcher` account (PBKDF2-SHA256 hashed password). Returns JWT bearer token.
- **`POST /api/auth/login`** — Authenticate and receive JWT bearer token.
- **`GET /api/auth/me`** — Return currently authenticated user profile (`Authorization: Bearer <token>`).

## Health Queries & Multimodal Workflow (`/api/queries`)

- **`POST /api/queries`** — Validate, normalize, and detect language (`en`, `kn`, `kn-en`) of a new health question.
  - Body: `{ "text": "...", "language": "auto|en|kn|kn-en", "config_id": "C0..C7", "image_present": false }`
  - Returns `201 Created` with `query_id`, `normalized_text`, `language`, `status`, `disclaimer`.
- **`POST /api/queries/{query_id}/image`** — Upload optional JPEG/PNG/WebP image (`multipart/form-data`: `file`, `consent=true`).
  - Rejects missing consent (`400`), invalid MIME/magic bytes (`415`), oversized file >5 MB (`413`).
  - Re-encodes image to strip EXIF metadata, writes under UUID filename, generates cautious non-diagnostic description.
- **`GET /api/queries/{query_id}/image/file`** — Stream uploaded image preview (checks ownership & retention deletion status).
- **`PUT /api/queries/{query_id}/image/review`** — Save human-corrected description (`action: "confirm"`) or explicitly skip (`action: "skip_uncorrected"`).
- **`DELETE /api/queries/{query_id}/image`** — Securely zero-overwrite and delete uploaded image from transient storage.
- **`POST /api/queries/{query_id}/process`** — Execute the full 26-step pipeline (normalizer → red-flag screen → hybrid retrieval → cited generation → claim extraction → NLI → KG verification → selective abstention → audit logging).
- **`GET /api/queries/{query_id}/status`** — Return stage-by-stage completion status and latency breakdown.
- **`GET /api/queries/{query_id}`** — Return full persisted result (response, mode label, citations, passages with 4 scores, claims, KG checks, image provenance, audit log).

## Audit Logging (`/api/audit`)

- **`GET /api/audit`** — Filterable list of sanitized audit logs (`red_flag_only`, `abstained_only`, `config_id`, `limit`). Scoped to public demo queries for anonymous users, own + demo queries for `user`, and all queries for `researcher`/`admin`.
- **`GET /api/audit/{query_id}`** — Full inspection record for a single query.

## Evaluation & Benchmarks (`/api/evaluation`)

- **`GET /api/evaluation/reference`** — Exact reported protocol benchmark tables (`data_origin: "reported_benchmark_reference"`).
- **`GET /api/evaluation/live/latest`** — Most recent live prototype run output (`latest_live_evaluation.json`).
- **`POST /api/evaluation/live/run`** — Trigger a real local prototype evaluation (`mode: "quick" | "full"`, `configs: [...]`).
- **`GET /api/evaluation/kg-stats`** — Summary counts of nodes, edges, entity types, and relation types in the PrimeKG-compatible graph.
