# Environment Variable Reference

Copy [.env.example](../.env.example) to `.env` and populate environment-specific values. **Never commit `.env` or real API keys to source control.**

| Variable | Default | Description |
|---|---|---|
| `OMNIMED_ENV` | `development` | Runtime mode (`development`, `staging`, `production`). |
| `OMNIMED_DEBUG` | `false` | Enables verbose debug behavior when `true`. |
| `DATABASE_URL` | `sqlite:///./data/omnimed.db` | SQLAlchemy database URI. Use `postgresql+psycopg://...` for PostgreSQL. |
| `SECRET_KEY` | dev placeholder | JWT signing secret (`HS256`). **Must** be replaced with a random >=32-byte key in production. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Bearer token lifetime in minutes. |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | `120` | Sliding-window API rate limit per client IP. |
| `CORS_ORIGINS` | `http://localhost:5173,...` | Comma-separated allowed CORS origins. |
| `UPLOAD_DIR` | `./data/uploads` | Local directory for transient EXIF-stripped image uploads. |
| `MAX_IMAGE_SIZE_MB` | `5` | Maximum image upload size in megabytes. |
| `ALLOWED_IMAGE_MIME_TYPES` | `image/jpeg,image/png,image/webp` | Allowlisted MIME types (also verified by magic bytes / Pillow). |
| `IMAGE_RETENTION_HOURS` | `24` | Hours before uploaded images are securely wiped by the retention policy. |
| `DEFAULT_PIPELINE_CONFIG` | `C6` | Default pipeline configuration (`C0`–`C7`). |
| `RRF_K` | `60` | Reciprocal Rank Fusion damping constant `k`. |
| `RETRIEVAL_TOP_K` | `10` | Final number of retrieved passages kept per query. |
| `CROSS_ENCODER_TOP_N` | `20` | Candidate pool size fed into cross-encoder re-ranking. |
| `MAX_REVISION_CYCLES` | `2` | Maximum Researcher/Resolver revision cycles in `C5` and `C6`. |
| `SELF_CONSISTENCY_SAMPLES` | `3` | Number of candidate drafts generated in `C7`. |
| `ENABLE_HF_MODELS` | `false` | Enables optional Hugging Face Transformers / SentenceTransformers backends. |
| `EMBEDDING_MODEL_NAME` | `pritamdeka/S-PubMedBert-MS-MARCO` | Biomedical dense embedding model identifier when HF enabled. |
| `CROSS_ENCODER_MODEL_NAME` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Cross-encoder re-ranker model identifier when HF enabled. |
| `NLI_MODEL_NAME` | `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` | NLI verification model identifier when HF enabled. |
| `VLM_MODEL_NAME` | `Salesforce/blip-image-captioning-base` | Vision-language captioner identifier when HF enabled. |
| `LLM_PROVIDER` | `local_grounded` | Plug-and-play LLM selector: `local_grounded`, `auto`, `gemini`, `openai`, `anthropic`, `groq`, `openrouter`, `deepseek`, `ollama`, or `openai_compatible`. |
| `LLM_API_BASE_URL` | provider default | Optional override base URL (required only for `openai_compatible` custom servers like vLLM/LM Studio). |
| `LLM_API_KEY` | empty | Generic API key override; falls back to provider-specific vars (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `DEEPSEEK_API_KEY`). |
| `LLM_MODEL_NAME` | provider default | Optional model override (e.g., `gemini-3.5-flash-lite`, `gpt-4o-mini`, `claude-sonnet-4-20250514`, `llama3.2`). |
| `LLM_TIMEOUT_SECONDS` | `25` | Timeout in seconds for external LLM HTTP calls. |
| `LLM_MAX_TOKENS` | `600` | Maximum output tokens requested from external LLM providers. |
| `LLM_TEMPERATURE` | `0.1` | Default sampling temperature for grounded generation. |
| `LLM_FALLBACK_TO_LOCAL` | `true` | Falls back safely to `local_grounded` if a configured cloud LLM fails or lacks credentials (recorded in `audit_logs.model_versions`). |
| `KG_BACKEND` | `json` | PrimeKG-compatible JSON graph (`json`) or optional Neo4j export. |
| `VITE_API_BASE_URL` | `http://localhost:8000` | Build-time API base URL for the Vite frontend (leave empty behind Nginx proxy). |
