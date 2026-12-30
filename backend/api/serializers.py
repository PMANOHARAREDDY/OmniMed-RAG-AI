"""DRF serializers for OmniMed-RAG API requests and responses."""
from __future__ import annotations

from rest_framework import serializers

from api.schemas import (
    IMAGE_CONDITIONS,
    IMAGE_WARNING,
    LANGUAGE_CHOICES,
    PIPELINE_CONFIG_IDS,
    SAFETY_DISCLAIMER,
)


class RegisterSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=2, max_length=120)
    email = serializers.CharField(min_length=5, max_length=255)
    password = serializers.CharField(min_length=8, max_length=128, write_only=True)

    def validate_email(self, value: str) -> str:
        v = value.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise serializers.ValidationError("Please provide a valid email address.")
        return v


class LoginSerializer(serializers.Serializer):
    email = serializers.CharField(min_length=5, max_length=255)
    password = serializers.CharField(min_length=1, max_length=128, write_only=True)


class QueryCreateSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=2000, trim_whitespace=False)
    language = serializers.ChoiceField(choices=LANGUAGE_CHOICES, default="auto")
    config_id = serializers.ChoiceField(choices=PIPELINE_CONFIG_IDS, default="C6")
    image_present = serializers.BooleanField(default=False)

    def validate_text(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("Health question cannot be empty.")
        if len(cleaned) < 3:
            raise serializers.ValidationError(
                "Please enter at least 3 characters describing your health question."
            )
        return cleaned


class ImageReviewSerializer(serializers.Serializer):
    reviewed_description = serializers.CharField(
        required=False, allow_null=True, allow_blank=True, max_length=1500
    )
    action = serializers.ChoiceField(
        choices=["confirm", "skip_uncorrected"], default="confirm"
    )


class ProcessQuerySerializer(serializers.Serializer):
    image_condition = serializers.ChoiceField(
        choices=IMAGE_CONDITIONS, required=False, allow_null=True
    )
    config_id = serializers.ChoiceField(
        choices=PIPELINE_CONFIG_IDS, required=False, allow_null=True
    )


class EvaluationRunSerializer(serializers.Serializer):
    mode = serializers.ChoiceField(choices=["quick", "full"], default="quick")
    configs = serializers.ListField(
        child=serializers.ChoiceField(choices=PIPELINE_CONFIG_IDS),
        required=False,
        default=lambda: ["C1", "C2", "C3", "C4", "C5", "C6", "C7"],
    )


def serialize_user(user) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def serialize_image(img) -> dict:
    return {
        "id": img.id,
        "query_id": img.query_id,
        "mime_type": img.mime_type,
        "size_bytes": img.size_bytes,
        "consent_given": img.consent_given,
        "generated_description": img.generated_description,
        "reviewed_description": img.reviewed_description,
        "review_status": img.review_status,
        "uncertainty_note": img.uncertainty_note,
        "warning": IMAGE_WARNING,
        "retention_expires_at": (
            img.retention_expires_at.isoformat() if img.retention_expires_at else None
        ),
        "preview_url": f"/api/queries/{img.query_id}/image/file",
    }


def serialize_passage(p) -> dict:
    return {
        "passage_id": p.passage_id,
        "source_id": p.source_id,
        "source_title": p.source_title,
        "source_type": p.source_type,
        "source_url": p.source_url,
        "passage_text": p.passage_text,
        "rank": p.rank,
        "dense_score": p.dense_score,
        "bm25_score": p.bm25_score,
        "rrf_score": p.rrf_score,
        "rerank_score": p.rerank_score,
    }


def serialize_kg_check(ch) -> dict:
    return {
        "id": ch.id,
        "linked_entities": ch.linked_entities or [],
        "relation": ch.relation,
        "graph_status": ch.graph_status,
        "conflict_details": ch.conflict_details,
    }


def serialize_claim(c) -> dict:
    return {
        "id": c.id,
        "claim_text": c.claim_text,
        "claim_type": c.claim_type,
        "weight": c.weight,
        "supporting_passage_ids": c.supporting_passage_ids or [],
        "entailment_score": c.entailment_score,
        "contradiction_score": c.contradiction_score,
        "kg_status": c.kg_status,
        "verdict": c.verdict,
        "action_taken": c.action_taken,
        "kg_checks": [serialize_kg_check(ch) for ch in c.kg_checks.all()],
    }


def serialize_response(resp) -> dict:
    return {
        "id": resp.id,
        "response_text": resp.response_text,
        "response_mode": resp.response_mode,
        "workflow_outcome": resp.workflow_outcome,
        "citation_list": resp.citation_list or [],
        "coverage_status": resp.coverage_status,
        "confidence_explanation": resp.confidence_explanation,
        "revision_count": resp.revision_count,
        "created_at": resp.created_at.isoformat() if resp.created_at else None,
    }


def serialize_audit_log(audit) -> dict:
    return {
        "id": audit.id,
        "query_id": audit.query_id,
        "configuration": audit.configuration,
        "model_versions": audit.model_versions or {},
        "latency_ms": audit.latency_ms,
        "stage_latencies_ms": audit.stage_latencies_ms or {},
        "red_flag_triggered": audit.red_flag_triggered,
        "red_flag_categories": audit.red_flag_categories or [],
        "abstention_triggered": audit.abstention_triggered,
        "abstention_reasons": audit.abstention_reasons or [],
        "unsupported_claim_index": audit.unsupported_claim_index,
        "sanitized_query_preview": audit.sanitized_query_preview,
        "created_at": audit.created_at.isoformat() if audit.created_at else None,
    }


def serialize_full_result(query) -> dict:
    img = getattr(query, "image", None)
    resp = getattr(query, "response", None)
    audit = getattr(query, "audit_log", None)
    image_out = serialize_image(img) if (img and img.deleted_at is None) else None
    passages = sorted(query.retrieved_passages.all(), key=lambda p: p.rank)

    return {
        "query_id": query.id,
        "original_text": query.original_text,
        "normalized_text": query.normalized_text,
        "language": query.language,
        "requested_language": query.requested_language,
        "config_id": query.config_id,
        "image_present": query.image_present,
        "image_condition": query.image_condition,
        "status": query.status,
        "created_at": query.created_at.isoformat() if query.created_at else None,
        "image": image_out,
        "response": serialize_response(resp) if resp else None,
        "retrieved_passages": [serialize_passage(p) for p in passages],
        "claims": [serialize_claim(c) for c in query.claims.all()],
        "audit_log": serialize_audit_log(audit) if audit else None,
        "disclaimer": SAFETY_DISCLAIMER,
    }
