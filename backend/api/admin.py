"""Django Admin registrations for OmniMed-RAG inspection."""
from django.contrib import admin

from api.models import (
    AuditLog,
    ClaimRecord,
    ImageRecord,
    KnowledgeGraphCheck,
    Query,
    ResponseRecord,
    RetrievedPassage,
    User,
)


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "email", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("email", "name")


@admin.register(Query)
class QueryAdmin(admin.ModelAdmin):
    list_display = ("id", "language", "config_id", "status", "image_present", "image_condition", "created_at")
    list_filter = ("language", "config_id", "status", "image_condition")
    search_fields = ("id", "original_text")


@admin.register(ImageRecord)
class ImageRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "query_id", "mime_type", "size_bytes", "consent_given", "review_status", "deleted_at")
    list_filter = ("mime_type", "consent_given", "review_status")


@admin.register(RetrievedPassage)
class RetrievedPassageAdmin(admin.ModelAdmin):
    list_display = ("id", "query_id", "passage_id", "rank", "dense_score", "bm25_score", "rrf_score", "rerank_score")
    list_filter = ("source_type",)
    search_fields = ("passage_id", "source_title")


@admin.register(ResponseRecord)
class ResponseRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "query_id", "response_mode", "workflow_outcome", "revision_count", "created_at")
    list_filter = ("response_mode", "workflow_outcome", "coverage_status")


@admin.register(ClaimRecord)
class ClaimRecordAdmin(admin.ModelAdmin):
    list_display = ("id", "query_id", "claim_type", "weight", "entailment_score", "contradiction_score", "kg_status", "verdict", "action_taken")
    list_filter = ("claim_type", "kg_status", "verdict", "action_taken")


@admin.register(KnowledgeGraphCheck)
class KnowledgeGraphCheckAdmin(admin.ModelAdmin):
    list_display = ("id", "claim_id", "relation", "graph_status")
    list_filter = ("relation", "graph_status")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "query_id", "configuration", "latency_ms", "red_flag_triggered", "abstention_triggered", "unsupported_claim_index", "created_at")
    list_filter = ("configuration", "red_flag_triggered", "abstention_triggered")
    search_fields = ("query_id", "sanitized_query_preview")
