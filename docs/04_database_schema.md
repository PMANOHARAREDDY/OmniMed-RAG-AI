# Database Schema Documentation

OmniMed-RAG uses **SQLAlchemy 2.0** supporting **SQLite** (zero-config local prototype default) and **PostgreSQL 16** (Docker Compose & production deployment via `DATABASE_URL`). Models live in [models.py](../../backend/app/models.py).

## Entity Relationship Overview

```mermaid
erDiagram
    users ||--o{ queries : submits
    queries ||--o| images : attaches
    queries ||--o{ retrieved_passages : retrieves
    queries ||--o| responses : produces
    queries ||--o{ claims : extracts
    responses ||--o{ claims : contains
    claims ||--o{ knowledge_graph_checks : verifies
    queries ||--o| audit_logs : logs
```

## Tables

### 1. `users`
- `id` (PK, `usr_*`), `name`, `email` (unique indexed), `password_hash` (`pbkdf2_sha256$260000$...`), `role` (`user` | `researcher` | `admin`), `created_at`.

### 2. `queries`
- `id` (PK, `qry_*`), `user_id` (nullable FK → `users.id`), `original_text`, `normalized_text`, `language` (`en` | `kn` | `kn-en`), `requested_language`, `config_id` (`C0`–`C7`), `image_present`, `image_condition` (`text_only` | `uncorrected_vlm` | `reviewed_vlm`), `status`, `created_at`.

### 3. `images`
- `id` (PK, `img_*`), `query_id` (unique FK → `queries.id`, CASCADE), `file_path` (UUID filename inside `UPLOAD_DIR`), `mime_type`, `size_bytes`, `consent_given`, `generated_description`, `reviewed_description`, `review_status`, `uncertainty_note`, `deleted_at`, `retention_expires_at`, `created_at`.

### 4. `retrieved_passages`
- `id` (PK, `ret_*`), `query_id` (FK → `queries.id`, CASCADE), `source_id`, `passage_id`, `source_title`, `source_type`, `source_url`, `passage_text`, `dense_score`, `bm25_score`, `rrf_score`, `rerank_score`, `rank`.

### 5. `responses`
- `id` (PK, `rsp_*`), `query_id` (unique FK → `queries.id`, CASCADE), `response_text`, `response_mode` (`Supported` | `Partially supported` | `Contradicted` | `Unresolved` | `Emergency escalation` | `Abstained`), `workflow_outcome` (`answered` | `escalated` | `revised` | `abstained`), `citation_list` (JSON), `coverage_status`, `confidence_explanation`, `revision_count`, `created_at`.

### 6. `claims`
- `id` (PK, `clm_*`), `query_id` (FK → `queries.id`), `response_id` (FK → `responses.id`), `claim_text`, `claim_type` (`information` | `recommendation` | `dosage` | `urgency`), `weight` (`1` | `2` | `3`), `supporting_passage_ids` (JSON), `entailment_score`, `contradiction_score`, `kg_status`, `verdict` (`supported` | `contradicted` | `unresolved`), `action_taken` (`retained` | `revised` | `removed`).

### 7. `knowledge_graph_checks`
- `id` (PK, `kgc_*`), `claim_id` (FK → `claims.id`, CASCADE), `linked_entities` (JSON), `relation`, `graph_status` (`consistent` | `conflicting` | `unmapped` | `insufficient_evidence`), `conflict_details`.

### 8. `audit_logs`
- `id` (PK, `aud_*`), `query_id` (unique FK → `queries.id`, CASCADE), `configuration`, `model_versions` (JSON), `latency_ms`, `stage_latencies_ms` (JSON), `red_flag_triggered`, `red_flag_categories` (JSON), `abstention_triggered`, `abstention_reasons` (JSON), `unsupported_claim_index` (`H_w`), `sanitized_query_preview` (emails, phones, secrets redacted), `created_at`.
