"""Environment-driven application configuration for OmniMed-RAG (Django backend)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR.parent / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    omnimed_env: str = "development"
    omnimed_debug: bool = False
    omnimed_app_name: str = "OmniMed-RAG Research Prototype"

    database_url: str = f"sqlite:///{(BACKEND_DIR / 'data' / 'omnimed.db').as_posix()}"

    secret_key: str = Field(
        default="dev-only-ephemeral-key-change-in-env-for-production",
        min_length=16,
    )
    access_token_expire_minutes: int = 60
    rate_limit_requests_per_minute: int = 120
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    upload_dir: str = str(BACKEND_DIR / "data" / "uploads")
    max_image_size_mb: int = 5
    allowed_image_mime_types: str = "image/jpeg,image/png,image/webp"
    image_retention_hours: int = 24

    default_pipeline_config: str = "C6"
    rrf_k: int = 60
    retrieval_top_k: int = 10
    cross_encoder_top_n: int = 20
    max_revision_cycles: int = 2
    self_consistency_samples: int = 3
    enable_live_web_sources: bool = True
    live_retrieval_timeout_seconds: int = 6

    enable_hf_models: bool = False
    embedding_model_name: str = "pritamdeka/S-PubMedBert-MS-MARCO"
    cross_encoder_model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    nli_model_name: str = "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli"
    vlm_model_name: str = "Salesforce/blip-image-captioning-base"

    llm_provider: str = "local_grounded"
    llm_api_base_url: str = ""
    llm_api_key: str = ""
    llm_model_name: str = ""
    llm_timeout_seconds: int = 25
    llm_max_tokens: int = 600
    llm_temperature: float = 0.1
    llm_fallback_to_local: bool = True

    # Provider-specific optional keys (auto-picked by llm_providers.py)
    gemini_api_key: str = ""
    google_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    deepseek_api_key: str = ""

    kg_backend: str = "json"
    neo4j_uri: str = ""
    neo4j_user: str = ""
    neo4j_password: str = ""

    # Paths
    corpus_path: Path = BACKEND_DIR / "data" / "medical_corpus.json"
    kg_path: Path = BACKEND_DIR / "data" / "knowledge_graph.json"
    adapter_train_path: Path = BACKEND_DIR / "data" / "adapter_train.json"
    red_flags_path: Path = BACKEND_DIR / "config" / "red_flags.json"
    indexes_dir: Path = BACKEND_DIR / "data" / "indexes"
    benchmarks_dir: Path = BACKEND_DIR / "data" / "benchmarks"
    eval_results_dir: Path = BACKEND_DIR / "data" / "evaluation_results"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_mime_list(self) -> List[str]:
        return [m.strip().lower() for m in self.allowed_image_mime_types.split(",") if m.strip()]

    @property
    def max_image_bytes(self) -> int:
        return self.max_image_size_mb * 1024 * 1024

    def model_versions(self, generator_override: str | None = None, llm_fallback: bool | None = None) -> dict:
        from api.pipeline.llm_providers import resolve_llm_config

        llm_cfg = resolve_llm_config(self)
        gen_label = generator_override or f"{llm_cfg.active_provider}:{llm_cfg.model}"
        versions = {
            "pipeline_version": "0.1.0-prototype",
            "web_framework": "django+drf",
            "embedding_backend": (
                f"hf:{self.embedding_model_name}"
                if self.enable_hf_models
                else "local:biomedical-tfidf-svd-v1+residual-adapter"
            ),
            "cross_encoder_backend": (
                f"hf:{self.cross_encoder_model_name}"
                if self.enable_hf_models
                else "local:lexical-entity-idf-reranker-v1"
            ),
            "nli_backend": (
                f"hf:{self.nli_model_name}"
                if self.enable_hf_models
                else "local:structured-clinical-nli-v1"
            ),
            "vlm_backend": (
                f"hf:{self.vlm_model_name}"
                if self.enable_hf_models
                else "local:cautious-visual-feature-descriptor-v1"
            ),
            "generator_backend": gen_label,
            "kg_backend": f"{self.kg_backend}:primekg-compatible-subset-v1",
            "red_flag_ruleset": "red_flags.json:v1.0.0",
        }
        if llm_fallback is not None:
            versions["llm_fallback_used"] = llm_fallback
        return versions


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    Path(s.upload_dir).mkdir(parents=True, exist_ok=True)
    s.indexes_dir.mkdir(parents=True, exist_ok=True)
    s.eval_results_dir.mkdir(parents=True, exist_ok=True)
    return s
