"""Django REST Framework views for OmniMed-RAG."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.db.models import Avg, Count, Q
from django.http import FileResponse
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from api.auth import authorize_query_access, is_admin_user, require_admin, require_user
from api.config import get_settings
from api.evaluation.reference_benchmark import REFERENCE_BENCHMARK_DATA
from api.evaluation.runner import run_live_evaluation
from api.models import AuditLog, ImageRecord, Query, User
from api.pipeline.knowledge_graph import get_knowledge_graph
from api.pipeline.llm_providers import get_llm_status
from api.pipeline.normalizer import normalize_query
from api.pipeline.orchestrator import execute_and_persist_query
from api.pipeline.retrieval import FAISS_AVAILABLE, get_retriever
from api.pipeline.vision import get_vision_describer
from api.schemas import SAFETY_DISCLAIMER
from api.security import (
    create_access_token,
    hash_password,
    secure_delete_file,
    validate_and_save_image,
    verify_password,
)
from api.serializers import (
    EvaluationRunSerializer,
    ImageReviewSerializer,
    LoginSerializer,
    ProcessQuerySerializer,
    QueryCreateSerializer,
    RegisterSerializer,
    serialize_audit_log,
    serialize_full_result,
    serialize_image,
    serialize_user,
)


def _first_error_message(errors: dict) -> str:
    for field, errs in errors.items():
        if isinstance(errs, list) and errs:
            return str(errs[0])
        return str(errs)
    return "Invalid request payload."


def _get_query_with_relations(query_id: str) -> Query | None:
    return (
        Query.objects.select_related("image", "response", "audit_log")
        .prefetch_related("retrieved_passages", "claims__kg_checks")
        .filter(pk=query_id)
        .first()
    )


def _parse_bool(val) -> bool:
    if isinstance(val, bool):
        return val
    return str(val or "").strip().lower() in {"1", "true", "yes", "on"}


def _optional_user(request) -> User | None:
    user = getattr(request, "user", None)
    return user if isinstance(user, User) else None


# ---------------------------------------------------------------------------
# Health & Root
# ---------------------------------------------------------------------------
@api_view(["GET"])
def root_view(request):
    return Response(
        {
            "name": "OmniMed-RAG API (Django)",
            "framework": "Django + Django REST Framework",
            "admin_url": "/admin/",
            "health_url": "/api/health",
            "disclaimer": SAFETY_DISCLAIMER,
        }
    )


@api_view(["GET"])
def health_check(request):
    settings = get_settings()
    payload = {
        "status": "ok",
        "app": settings.omnimed_app_name,
        "disclaimer": SAFETY_DISCLAIMER,
    }
    if is_admin_user(_optional_user(request)):
        ret = get_retriever()
        kg = get_knowledge_graph()
        payload.update(
            {
                "framework": "Django + DRF",
                "environment": settings.omnimed_env,
                "corpus_size": len(ret.passages),
                "faiss_enabled": FAISS_AVAILABLE,
                "kg_nodes": len(kg.nodes),
                "kg_edges": len(kg.edges),
                "default_config": settings.default_pipeline_config,
                "llm": get_llm_status(settings),
                "model_versions": settings.model_versions(),
            }
        )
    return Response(payload)


@api_view(["GET"])
def llm_status(request):
    require_admin(request)
    return Response(get_llm_status())


@api_view(["GET"])
def admin_analytics(request):
    require_admin(request)
    from collections import defaultdict
    from api.evaluation.metrics import percentile
    from api.models import ClaimRecord, ResponseRecord, RetrievedPassage

    settings = get_settings()
    ret = get_retriever()
    kg = get_knowledge_graph()

    total_queries = Query.objects.count()
    completed_queries = Query.objects.filter(status="completed").count()
    image_query_count = Query.objects.filter(image_present=True).count()
    total_users = User.objects.count()

    audits = list(
        AuditLog.objects.select_related("query", "query__response").order_by("-created_at")
    )
    audit_count = len(audits)
    red_flag_count = sum(1 for a in audits if a.red_flag_triggered)
    abstention_count = sum(1 for a in audits if a.abstention_triggered)
    latencies = [float(a.latency_ms) for a in audits]
    avg_latency_ms = round(sum(latencies) / audit_count, 2) if audit_count else 0.0
    p50_latency_ms = round(percentile(latencies, 0.50), 2) if audit_count else 0.0
    p95_latency_ms = round(percentile(latencies, 0.95), 2) if audit_count else 0.0

    hw_vals = [float(a.unsupported_claim_index) for a in audits if a.unsupported_claim_index is not None]
    avg_hw = round(sum(hw_vals) / len(hw_vals), 4) if hw_vals else None

    # Per-stage average latency (ms) & actual generator backend / fallback counts
    stage_sums: dict[str, float] = defaultdict(float)
    stage_counts: dict[str, int] = defaultdict(int)
    backend_counts: dict[str, int] = defaultdict(int)
    llm_fallback_count = 0
    llm_external_count = 0
    for a in audits:
        for st, ms in (a.stage_latencies_ms or {}).items():
            stage_sums[st] += float(ms)
            stage_counts[st] += 1
        mv = a.model_versions or {}
        gen_b = str(mv.get("generator_backend") or "unknown")
        backend_counts[gen_b] += 1
        if mv.get("llm_fallback_used") is True:
            llm_fallback_count += 1
        elif gen_b != "unknown" and not gen_b.startswith("local_grounded"):
            llm_external_count += 1

    llm_attempts = llm_external_count + llm_fallback_count
    stage_order = (
        "normalization",
        "red_flag",
        "retrieval",
        "generation",
        "claim_extraction",
        "nli_verification",
        "kg_verification",
        "abstention",
    )
    stage_latencies_avg = [
        {"stage": st, "avg_ms": round(stage_sums[st] / stage_counts[st], 2)}
        for st in stage_order
        if stage_counts[st] > 0
    ]

    # Claim metrics grouped by type and verdict
    all_claims = list(ClaimRecord.objects.values("claim_type", "verdict"))
    total_claims = len(all_claims)
    supported_claims = sum(1 for c in all_claims if c["verdict"] == "supported")
    contradicted_claims = sum(1 for c in all_claims if c["verdict"] == "contradicted")
    unresolved_claims = sum(1 for c in all_claims if c["verdict"] == "unresolved")
    claim_type_map: dict[str, dict[str, int]] = {
        t: {"supported": 0, "contradicted": 0, "unresolved": 0}
        for t in ("information", "recommendation", "dosage", "urgency")
    }
    for c in all_claims:
        ct = c["claim_type"]
        vd = c["verdict"]
        if ct in claim_type_map and vd in claim_type_map[ct]:
            claim_type_map[ct][vd] += 1
    claims_by_type = [{"claim_type": ct, **counts} for ct, counts in claim_type_map.items()]

    # Daily query volume (actual DB dates, sorted chronologically)
    daily_map: dict[str, int] = defaultdict(int)
    for dt in Query.objects.values_list("created_at", flat=True):
        if dt is not None:
            daily_map[dt.strftime("%Y-%m-%d")] += 1
    daily_volume = [{"date": d, "queries": daily_map[d]} for d in sorted(daily_map.keys())[-14:]]

    by_mode_qs = (
        ResponseRecord.objects.values("response_mode")
        .annotate(count=Count("id"))
        .order_by("-count")
    )
    by_lang_qs = (
        Query.objects.values("language").annotate(count=Count("id")).order_by("-count")
    )
    by_cfg_qs = (
        Query.objects.values("config_id").annotate(count=Count("id")).order_by("config_id")
    )

    recent_queries = []
    for r in audits[:15]:
        resp = getattr(r.query, "response", None) if r.query else None
        mv = r.model_versions or {}
        recent_queries.append(
            {
                "query_id": r.query_id,
                "sanitized_query_preview": r.sanitized_query_preview,
                "language": r.query.language if r.query else "en",
                "configuration": r.configuration,
                "response_mode": resp.response_mode if resp else "Pending",
                "red_flag_triggered": r.red_flag_triggered,
                "abstention_triggered": r.abstention_triggered,
                "unsupported_claim_index": r.unsupported_claim_index,
                "generator_backend": str(mv.get("generator_backend") or "unknown"),
                "llm_fallback_used": bool(mv.get("llm_fallback_used", False)),
                "llm_fallback_reason": mv.get("llm_fallback_reason"),
                "latency_ms": r.latency_ms,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )

    # Source grounding metrics across actually saved/cited passages
    source_rows = list(RetrievedPassage.objects.values_list("source_type", flat=True))
    live_pubmed_cited = sum(1 for st in source_rows if st == "pubmed_live")
    live_medlineplus_cited = sum(1 for st in source_rows if st == "medlineplus_live")
    live_europepmc_cited = sum(1 for st in source_rows if st == "europepmc_live")
    local_corpus_cited = len(source_rows) - live_pubmed_cited - live_medlineplus_cited - live_europepmc_cited
    cited_responses = ResponseRecord.objects.exclude(citation_list=[]).count()
    total_responses = ResponseRecord.objects.count()
    cited_response_rate_pct = round(100.0 * cited_responses / total_responses, 1) if total_responses else 0.0

    denom = max(audit_count, 1)
    return Response(
        {
            "summary": {
                "total_queries": total_queries,
                "completed_queries": completed_queries,
                "red_flag_count": red_flag_count,
                "red_flag_rate_pct": round(100.0 * red_flag_count / denom, 1) if audit_count else 0.0,
                "abstention_count": abstention_count,
                "abstention_rate_pct": round(100.0 * abstention_count / denom, 1) if audit_count else 0.0,
                "image_query_count": image_query_count,
                "total_users": total_users,
                "avg_latency_ms": avg_latency_ms,
                "p50_latency_ms": p50_latency_ms,
                "p95_latency_ms": p95_latency_ms,
                "avg_hw": avg_hw,
                "total_claims": total_claims,
                "supported_claims": supported_claims,
                "contradicted_claims": contradicted_claims,
                "unresolved_claims": unresolved_claims,
                "claim_support_rate_pct": round(100.0 * supported_claims / total_claims, 1) if total_claims else 0.0,
                "llm_external_count": llm_external_count,
                "llm_fallback_count": llm_fallback_count,
                "llm_fallback_rate_pct": round(100.0 * llm_fallback_count / llm_attempts, 1) if llm_attempts else 0.0,
                "total_sources_cited": len(source_rows),
                "live_pubmed_cited": live_pubmed_cited,
                "live_medlineplus_cited": live_medlineplus_cited,
                "live_europepmc_cited": live_europepmc_cited,
                "local_corpus_cited": local_corpus_cited,
                "cited_response_rate_pct": cited_response_rate_pct,
            },
            "by_response_mode": [
                {"mode": row["response_mode"], "count": row["count"]} for row in by_mode_qs
            ],
            "by_language": [
                {"language": row["language"], "count": row["count"]} for row in by_lang_qs
            ],
            "by_config": [
                {"config": row["config_id"], "count": row["count"]} for row in by_cfg_qs
            ],
            "by_generator_backend": [
                {"backend": b, "count": cnt}
                for b, cnt in sorted(backend_counts.items(), key=lambda x: -x[1])
            ],
            "stage_latencies_avg_ms": stage_latencies_avg,
            "claims_by_type": claims_by_type,
            "daily_volume": daily_volume,
            "system": {
                "framework": "Django + DRF",
                "environment": settings.omnimed_env,
                "corpus_size": len(ret.passages),
                "faiss_enabled": FAISS_AVAILABLE,
                "kg_nodes": len(kg.nodes),
                "kg_edges": len(kg.edges),
                "default_config": settings.default_pipeline_config,
                "llm": get_llm_status(settings),
            },
            "recent_queries": recent_queries,
        }
    )


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
@api_view(["POST"])
def auth_register(request):
    ser = RegisterSerializer(data=request.data)
    if not ser.is_valid():
        return Response(
            {"detail": _first_error_message(ser.errors), "errors": ser.errors},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    data = ser.validated_data
    if User.objects.filter(email=data["email"]).exists():
        return Response(
            {"detail": "An account with this email already exists."},
            status=status.HTTP_409_CONFLICT,
        )
    user = User.objects.create(
        name=data["name"].strip(),
        email=data["email"],
        password_hash=hash_password(data["password"]),
        role="user",
    )
    token = create_access_token(user.id, user.role)
    return Response(
        {"access_token": token, "token_type": "bearer", "user": serialize_user(user)},
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
def auth_login(request):
    ser = LoginSerializer(data=request.data)
    if not ser.is_valid():
        return Response(
            {"detail": _first_error_message(ser.errors), "errors": ser.errors},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    email = ser.validated_data["email"].strip().lower()
    password = ser.validated_data["password"]
    user = User.objects.filter(email=email).first()
    if not user or not verify_password(password, user.password_hash):
        return Response(
            {"detail": "Invalid email or password."},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    token = create_access_token(user.id, user.role)
    return Response(
        {"access_token": token, "token_type": "bearer", "user": serialize_user(user)}
    )


@api_view(["GET"])
def auth_me(request):
    user = require_user(request)
    return Response(serialize_user(user))


# ---------------------------------------------------------------------------
# Queries & Multimodal Image Workflow
# ---------------------------------------------------------------------------
@api_view(["POST"])
def create_query(request):
    user = require_user(request)
    ser = QueryCreateSerializer(data=request.data)
    if not ser.is_valid():
        return Response(
            {"detail": _first_error_message(ser.errors), "errors": ser.errors},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    data = ser.validated_data
    # Non-admin end users always run the full safety-verified C6 pipeline
    effective_config = data["config_id"] if is_admin_user(user) else get_settings().default_pipeline_config
    norm = normalize_query(data["text"], requested_language=data["language"])
    query = Query.objects.create(
        user=user,
        original_text=norm.original_text,
        normalized_text=norm.normalized_text,
        language=norm.detected_language,
        requested_language=data["language"],
        config_id=effective_config,
        image_present=data["image_present"],
        status="awaiting_image" if data["image_present"] else "ready_to_process",
        image_condition="text_only",
    )
    return Response(
        {
            "query_id": query.id,
            "normalized_text": query.normalized_text,
            "language": query.language,
            "requested_language": query.requested_language,
            "config_id": query.config_id,
            "image_present": query.image_present,
            "status": query.status,
            "disclaimer": SAFETY_DISCLAIMER,
        },
        status=status.HTTP_201_CREATED,
    )


class QueryImageView(APIView):
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, query_id: str):
        user = require_user(request)
        query = Query.objects.filter(pk=query_id).first()
        if not query:
            return Response({"detail": "Query not found."}, status=status.HTTP_404_NOT_FOUND)
        authorize_query_access(query, user)

        consent = _parse_bool(request.data.get("consent", False))
        if not consent:
            return Response(
                {"detail": "Explicit user consent is required before uploading or processing a medical image."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        uploaded = request.FILES.get("file")
        if uploaded is None:
            return Response({"detail": "No image file provided."}, status=status.HTTP_400_BAD_REQUEST)

        settings = get_settings()
        raw = uploaded.read()
        saved_path, verified_mime, size_bytes = validate_and_save_image(
            raw_bytes=raw,
            declared_mime=uploaded.content_type,
            upload_dir=settings.upload_dir,
        )

        existing_img = ImageRecord.objects.filter(query=query).first()
        if existing_img:
            secure_delete_file(existing_img.file_path)
            existing_img.delete()

        desc = get_vision_describer().describe(saved_path)
        expires = datetime.now(timezone.utc) + timedelta(hours=settings.image_retention_hours)

        img = ImageRecord.objects.create(
            query=query,
            file_path=saved_path,
            mime_type=verified_mime,
            size_bytes=size_bytes,
            consent_given=True,
            generated_description=desc.description,
            reviewed_description=None,
            review_status="pending_review",
            uncertainty_note=f"{desc.uncertainty_note} [confidence: {desc.confidence_level}; backend: {desc.backend_used}]",
            retention_expires_at=expires,
        )
        query.image_present = True
        query.image_condition = "uncorrected_vlm"
        query.status = "awaiting_image_review"
        query.save(update_fields=["image_present", "image_condition", "status"])
        return Response(serialize_image(img), status=status.HTTP_201_CREATED)

    def delete(self, request, query_id: str):
        user = require_user(request)
        query = Query.objects.select_related("image").filter(pk=query_id).first()
        img = getattr(query, "image", None) if query else None
        if not query or not img:
            return Response({"detail": "Image not found."}, status=status.HTTP_404_NOT_FOUND)
        authorize_query_access(query, user)

        deleted = secure_delete_file(img.file_path)
        img.deleted_at = datetime.now(timezone.utc)
        img.review_status = "deleted"
        img.save(update_fields=["deleted_at", "review_status"])
        query.image_present = False
        query.image_condition = "text_only"
        query.save(update_fields=["image_present", "image_condition"])
        return Response({"deleted": True, "file_wiped": deleted, "query_id": query_id})


@api_view(["GET"])
def get_image_file(request, query_id: str):
    user = require_user(request)
    query = Query.objects.select_related("image").filter(pk=query_id).first()
    img = getattr(query, "image", None) if query else None
    if not query or not img or img.deleted_at is not None:
        return Response(
            {"detail": "Image not found or already deleted."},
            status=status.HTTP_404_NOT_FOUND,
        )
    authorize_query_access(query, user)
    p = Path(img.file_path)
    if not p.exists():
        return Response(
            {"detail": "Image file is no longer available."},
            status=status.HTTP_404_NOT_FOUND,
        )
    return FileResponse(p.open("rb"), content_type=img.mime_type)


@api_view(["PUT"])
@parser_classes([JSONParser])
def review_image_description(request, query_id: str):
    user = require_user(request)
    query = Query.objects.select_related("image").filter(pk=query_id).first()
    img = getattr(query, "image", None) if query else None
    if not query or not img or img.deleted_at is not None:
        return Response({"detail": "Image record not found."}, status=status.HTTP_404_NOT_FOUND)
    authorize_query_access(query, user)

    ser = ImageReviewSerializer(data=request.data)
    if not ser.is_valid():
        return Response(
            {"detail": _first_error_message(ser.errors), "errors": ser.errors},
            status=status.HTTP_400_BAD_REQUEST,
        )
    action = ser.validated_data["action"]
    if action == "skip_uncorrected":
        img.review_status = "skipped_uncorrected"
        img.reviewed_description = None
        query.image_condition = "uncorrected_vlm"
    else:
        corrected = (ser.validated_data.get("reviewed_description") or "").strip()
        if not corrected:
            return Response(
                {"detail": "Please enter or confirm the visual description."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        img.reviewed_description = corrected
        img.review_status = "reviewed"
        query.image_condition = "reviewed_vlm"

    img.save(update_fields=["review_status", "reviewed_description"])
    query.status = "ready_to_process"
    query.save(update_fields=["image_condition", "status"])
    return Response(serialize_image(img))





@api_view(["POST"])
def process_query(request, query_id: str):
    req_user = require_user(request)
    query = Query.objects.select_related("image").filter(pk=query_id).first()
    if not query:
        return Response({"detail": "Query not found."}, status=status.HTTP_404_NOT_FOUND)
    authorize_query_access(query, req_user)

    cfg = None
    cond = None
    if request.data:
        ser = ProcessQuerySerializer(data=request.data)
        if not ser.is_valid():
            return Response(
                {"detail": _first_error_message(ser.errors), "errors": ser.errors},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        if is_admin_user(req_user):
            cfg = ser.validated_data.get("config_id")
        cond = ser.validated_data.get("image_condition")

    execute_and_persist_query(query, config_id=cfg, image_condition=cond)
    refreshed = _get_query_with_relations(query_id)
    return Response(serialize_full_result(refreshed))


@api_view(["GET"])
def get_query_status(request, query_id: str):
    user = require_user(request)
    query = Query.objects.select_related("audit_log", "response").filter(pk=query_id).first()
    if not query:
        return Response({"detail": "Query not found."}, status=status.HTTP_404_NOT_FOUND)
    authorize_query_access(query, user)

    audit = getattr(query, "audit_log", None)
    lats = audit.stage_latencies_ms if audit else {}
    done = query.status == "completed"
    rf = audit.red_flag_triggered if audit else False

    stages = [
        {
            "key": "normalization",
            "label": "Query Normalization & Language Detection",
            "status": "completed" if done or query.normalized_text else "pending",
            "latency_ms": lats.get("normalization", 0.0),
        },
        {
            "key": "red_flag",
            "label": "Red-Flag Emergency Screening",
            "status": "escalated" if rf else ("completed" if done else "pending"),
            "latency_ms": lats.get("red_flag", 0.0),
        },
        {
            "key": "retrieval",
            "label": "Hybrid Retrieval (FAISS + BM25 + RRF + Re-rank)",
            "status": "skipped" if rf else ("completed" if done else "pending"),
            "latency_ms": lats.get("retrieval", 0.0),
        },
        {
            "key": "verification",
            "label": "Generation, Claim Extraction, NLI & KG Verification",
            "status": "skipped" if rf else ("completed" if done else "pending"),
            "latency_ms": round(
                lats.get("generation", 0.0)
                + lats.get("claim_extraction", 0.0)
                + lats.get("nli_verification", 0.0)
                + lats.get("kg_verification", 0.0)
                + lats.get("abstention", 0.0),
                2,
            ),
        },
    ]

    return Response(
        {
            "query_id": query.id,
            "status": query.status,
            "normalized_text": query.normalized_text,
            "language": query.language,
            "requested_language": query.requested_language,
            "config_id": query.config_id,
            "image_present": query.image_present,
            "image_condition": query.image_condition,
            "stages": stages,
            "disclaimer": SAFETY_DISCLAIMER,
        }
    )


@api_view(["GET"])
def get_query_result(request, query_id: str):
    user = require_user(request)
    query = _get_query_with_relations(query_id)
    if not query:
        return Response({"detail": "Query not found."}, status=status.HTTP_404_NOT_FOUND)
    authorize_query_access(query, user)
    return Response(serialize_full_result(query))


# ---------------------------------------------------------------------------
# Audit Logging (Admin / Researcher only)
# ---------------------------------------------------------------------------
@api_view(["GET"])
def list_audit_logs(request):
    require_admin(request)
    try:
        limit = int(request.query_params.get("limit", 50))
    except ValueError:
        limit = 50
    limit = max(1, min(limit, 200))
    red_flag_only = _parse_bool(request.query_params.get("red_flag_only"))
    abstained_only = _parse_bool(request.query_params.get("abstained_only"))
    config_id = request.query_params.get("config_id")

    qs = AuditLog.objects.select_related("query", "query__response")

    if red_flag_only:
        qs = qs.filter(red_flag_triggered=True)
    if abstained_only:
        qs = qs.filter(abstention_triggered=True)
    if config_id:
        qs = qs.filter(configuration=config_id)

    rows = list(qs.order_by("-created_at")[:limit])
    items = []
    for r in rows:
        resp = getattr(r.query, "response", None) if r.query else None
        items.append(
            {
                **serialize_audit_log(r),
                "response_mode": resp.response_mode if resp else "Pending",
                "workflow_outcome": resp.workflow_outcome if resp else "pending",
                "language": r.query.language if r.query else "en",
                "image_present": r.query.image_present if r.query else False,
            }
        )
    return Response({"total": len(items), "items": items})


@api_view(["GET"])
def get_audit_detail(request, query_id: str):
    require_admin(request)
    query = _get_query_with_relations(query_id)
    if not query:
        return Response({"detail": "Query not found."}, status=status.HTTP_404_NOT_FOUND)
    return Response(serialize_full_result(query))


# ---------------------------------------------------------------------------
# Evaluation & Knowledge Graph Stats (Admin / Researcher only)
# ---------------------------------------------------------------------------
@api_view(["GET"])
def get_reference_benchmark(request):
    require_admin(request)
    return Response(REFERENCE_BENCHMARK_DATA)


@api_view(["GET"])
def get_latest_live_evaluation(request):
    require_admin(request)
    path = get_settings().eval_results_dir / "latest_live_evaluation.json"
    if not path.exists():
        return Response(
            {
                "available": False,
                "message": "No live prototype evaluation run saved yet. Trigger POST /api/evaluation/live/run or run backend/scripts/run_evaluation.py.",
            }
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    data["available"] = True
    return Response(data)


@api_view(["POST"])
def trigger_live_evaluation(request):
    require_admin(request)
    ser = EvaluationRunSerializer(data=request.data or {})
    if not ser.is_valid():
        return Response(
            {"detail": _first_error_message(ser.errors), "errors": ser.errors},
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    try:
        report = run_live_evaluation(
            mode=ser.validated_data["mode"],
            configs=list(ser.validated_data["configs"]),
            save_outputs=True,
        )
        report["available"] = True
        return Response(report)
    except FileNotFoundError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


@api_view(["GET"])
def get_kg_stats(request):
    require_admin(request)
    return Response(get_knowledge_graph().stats())
