"""Structured audit logging helper using Django ORM with sensitive-data redaction."""
from __future__ import annotations

from api.config import get_settings
from api.models import AuditLog, Query
from api.security import sanitize_for_audit


def get_settings_model_versions(
    settings, generator_override: str | None = None, llm_fallback: bool | None = None, llm_fallback_reason: str | None = None
) -> dict:
    versions = settings.model_versions(
        generator_override=generator_override,
        llm_fallback=llm_fallback,
    )
    if llm_fallback and llm_fallback_reason:
        versions["llm_fallback_reason"] = llm_fallback_reason
    return versions


def write_audit_log(
    *,
    query: Query,
    original_text: str,
    configuration: str,
    latency_ms: float,
    stage_latencies_ms: dict[str, float],
    red_flag_triggered: bool,
    red_flag_categories: list[str],
    abstention_triggered: bool,
    abstention_reasons: list[str],
    unsupported_claim_index: float | None,
    generator_backend: str | None = None,
    llm_fallback_used: bool | None = None,
    llm_fallback_reason: str | None = None,
) -> AuditLog:
    settings = get_settings()
    defaults = {
        "configuration": configuration,
        "model_versions": get_settings_model_versions(
            settings,
            generator_override=generator_backend,
            llm_fallback=llm_fallback_used,
            llm_fallback_reason=llm_fallback_reason,
        ),
        "latency_ms": round(latency_ms, 2),
        "stage_latencies_ms": {k: round(v, 2) for k, v in stage_latencies_ms.items()},
        "red_flag_triggered": red_flag_triggered,
        "red_flag_categories": red_flag_categories,
        "abstention_triggered": abstention_triggered,
        "abstention_reasons": abstention_reasons,
        "unsupported_claim_index": unsupported_claim_index,
        "sanitized_query_preview": sanitize_for_audit(original_text),
    }
    audit, _ = AuditLog.objects.update_or_create(query=query, defaults=defaults)
    return audit
