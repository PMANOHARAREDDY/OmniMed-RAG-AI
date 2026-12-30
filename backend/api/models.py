"""Django ORM models matching the OmniMed-RAG database schema (100% compatible with existing omnimed.db)."""
from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone


def new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex[:16]
    return f"{prefix}_{uid}" if prefix else uid


def new_user_id() -> str:
    return new_id("usr")


def new_query_id() -> str:
    return new_id("qry")


def new_image_id() -> str:
    return new_id("img")


def new_retrieval_id() -> str:
    return new_id("ret")


def new_response_id() -> str:
    return new_id("rsp")


def new_claim_id() -> str:
    return new_id("clm")


def new_kg_check_id() -> str:
    return new_id("kgc")


def new_audit_id() -> str:
    return new_id("aud")


class User(models.Model):
    id = models.CharField(max_length=40, primary_key=True, default=new_user_id)
    name = models.CharField(max_length=120)
    email = models.CharField(max_length=255, unique=True, db_index=True)
    password_hash = models.CharField(max_length=255)
    role = models.CharField(max_length=40, default="user")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "users"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.email} ({self.role})"


class Query(models.Model):
    id = models.CharField(max_length=40, primary_key=True, default=new_query_id)
    user = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="queries",
        db_column="user_id",
    )
    original_text = models.TextField()
    normalized_text = models.TextField(default="", blank=True)
    language = models.CharField(max_length=20, default="en")
    requested_language = models.CharField(max_length=20, default="auto")
    config_id = models.CharField(max_length=10, default="C6")
    image_present = models.BooleanField(default=False)
    status = models.CharField(max_length=40, default="submitted")
    image_condition = models.CharField(max_length=30, default="text_only")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "queries"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.id} [{self.config_id}/{self.language}]"


class ImageRecord(models.Model):
    id = models.CharField(max_length=40, primary_key=True, default=new_image_id)
    query = models.OneToOneField(
        Query,
        on_delete=models.CASCADE,
        related_name="image",
        db_column="query_id",
    )
    file_path = models.CharField(max_length=500)
    mime_type = models.CharField(max_length=80, default="image/jpeg")
    size_bytes = models.IntegerField(default=0)
    consent_given = models.BooleanField(default=False)
    generated_description = models.TextField(default="", blank=True)
    reviewed_description = models.TextField(null=True, blank=True)
    review_status = models.CharField(max_length=30, default="pending_review")
    uncertainty_note = models.TextField(default="", blank=True)
    deleted_at = models.DateTimeField(null=True, blank=True)
    retention_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "images"

    def __str__(self) -> str:
        return f"{self.id} ({self.review_status})"


class RetrievedPassage(models.Model):
    id = models.CharField(max_length=40, primary_key=True, default=new_retrieval_id)
    query = models.ForeignKey(
        Query,
        on_delete=models.CASCADE,
        related_name="retrieved_passages",
        db_column="query_id",
    )
    source_id = models.CharField(max_length=80)
    passage_id = models.CharField(max_length=40, default="", blank=True)
    source_title = models.CharField(max_length=255, default="", blank=True)
    source_type = models.CharField(max_length=80, default="", blank=True)
    source_url = models.CharField(max_length=500, default="", blank=True)
    passage_text = models.TextField()
    dense_score = models.FloatField(default=0.0)
    bm25_score = models.FloatField(default=0.0)
    rrf_score = models.FloatField(default=0.0)
    rerank_score = models.FloatField(default=0.0)
    rank = models.IntegerField(default=1)

    class Meta:
        db_table = "retrieved_passages"
        ordering = ["rank"]

    def __str__(self) -> str:
        return f"{self.passage_id} (#{self.rank})"


class ResponseRecord(models.Model):
    id = models.CharField(max_length=40, primary_key=True, default=new_response_id)
    query = models.OneToOneField(
        Query,
        on_delete=models.CASCADE,
        related_name="response",
        db_column="query_id",
    )
    response_text = models.TextField()
    response_mode = models.CharField(max_length=40)
    workflow_outcome = models.CharField(max_length=30, default="answered")
    citation_list = models.JSONField(default=list)
    coverage_status = models.CharField(max_length=40, default="substantive")
    confidence_explanation = models.TextField(default="", blank=True)
    revision_count = models.IntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "responses"

    def __str__(self) -> str:
        return f"{self.id} ({self.response_mode})"


class ClaimRecord(models.Model):
    id = models.CharField(max_length=40, primary_key=True, default=new_claim_id)
    query = models.ForeignKey(
        Query,
        on_delete=models.CASCADE,
        related_name="claims",
        db_column="query_id",
    )
    response = models.ForeignKey(
        ResponseRecord,
        on_delete=models.CASCADE,
        related_name="claims",
        db_column="response_id",
    )
    claim_text = models.TextField()
    claim_type = models.CharField(max_length=30)
    weight = models.IntegerField(default=1)
    supporting_passage_ids = models.JSONField(default=list)
    entailment_score = models.FloatField(default=0.0)
    contradiction_score = models.FloatField(default=0.0)
    kg_status = models.CharField(max_length=40, default="unmapped")
    verdict = models.CharField(max_length=30, default="unresolved")
    action_taken = models.CharField(max_length=30, default="retained")

    class Meta:
        db_table = "claims"

    def __str__(self) -> str:
        return f"{self.id} [{self.claim_type}/{self.verdict}]"


class KnowledgeGraphCheck(models.Model):
    id = models.CharField(max_length=40, primary_key=True, default=new_kg_check_id)
    claim = models.ForeignKey(
        ClaimRecord,
        on_delete=models.CASCADE,
        related_name="kg_checks",
        db_column="claim_id",
    )
    linked_entities = models.JSONField(default=list)
    relation = models.CharField(max_length=80, default="none")
    graph_status = models.CharField(max_length=40, default="unmapped")
    conflict_details = models.TextField(default="", blank=True)

    class Meta:
        db_table = "knowledge_graph_checks"

    def __str__(self) -> str:
        return f"{self.id} ({self.relation}: {self.graph_status})"


class AuditLog(models.Model):
    id = models.CharField(max_length=40, primary_key=True, default=new_audit_id)
    query = models.OneToOneField(
        Query,
        on_delete=models.CASCADE,
        related_name="audit_log",
        db_column="query_id",
    )
    configuration = models.CharField(max_length=20, default="C6")
    model_versions = models.JSONField(default=dict)
    latency_ms = models.FloatField(default=0.0)
    stage_latencies_ms = models.JSONField(default=dict)
    red_flag_triggered = models.BooleanField(default=False)
    red_flag_categories = models.JSONField(default=list)
    abstention_triggered = models.BooleanField(default=False)
    abstention_reasons = models.JSONField(default=list)
    unsupported_claim_index = models.FloatField(null=True, blank=True)
    sanitized_query_preview = models.CharField(max_length=300, default="", blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "audit_logs"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.id} ({self.configuration})"
