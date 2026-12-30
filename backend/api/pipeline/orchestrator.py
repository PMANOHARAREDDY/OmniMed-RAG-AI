"""End-to-end OmniMed-RAG pipeline orchestrator (Django ORM persistence)."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction

from api.config import get_settings

from api.models import (
    ClaimRecord,
    ImageRecord,
    KnowledgeGraphCheck,
    Query,
    ResponseRecord,
    RetrievedPassage,
)
from api.pipeline.abstention import ABSTENTION_MESSAGE, decide_abstention
from api.pipeline.audit import write_audit_log
from api.pipeline.claims import ExtractedClaim, extract_atomic_claims
from api.pipeline.generator import get_generator
from api.pipeline.knowledge_graph import get_knowledge_graph
from api.pipeline.live_retrieval import fetch_live_medical_evidence, filter_relevant_local_passages
from api.pipeline.nli import get_nli_verifier
from api.pipeline.normalizer import normalize_query
from api.pipeline.red_flag import get_red_flag_screener
from api.pipeline.retrieval import PassageCandidate, get_retriever


@dataclass
class PipelineRunOutput:
    query_text: str
    normalized_text: str
    language: str
    config_id: str
    red_flag_triggered: bool
    red_flag_categories: list[str]
    response_text: str
    response_mode: str
    workflow_outcome: str
    coverage_status: str
    citations: list[dict[str, Any]]
    passages: list[PassageCandidate]
    claims: list[ExtractedClaim]
    abstention_triggered: bool
    abstention_reasons: list[str]
    unsupported_claim_index: float | None
    confidence_explanation: str
    revision_count: int
    total_latency_ms: float
    stage_latencies_ms: dict[str, float] = field(default_factory=dict)
    generator_backend: str | None = None
    llm_fallback_used: bool | None = None
    llm_fallback_reason: str | None = None


def run_pipeline_memory(
    *,
    query_text: str,
    requested_language: str = "auto",
    config_id: str = "C6",
    image_description: str | None = None,
    image_too_uncertain: bool = False,
    red_flag_enabled: bool = True,
    allow_live_web: bool = True,
) -> PipelineRunOutput:
    """Runs the full OmniMed-RAG pipeline in memory (used by both Django API and Evaluation Runner)."""
    t_total_start = time.perf_counter()
    stage_ms: dict[str, float] = {}

    # 1. Normalize & detect language
    t0 = time.perf_counter()
    norm = normalize_query(query_text, requested_language=requested_language)
    stage_ms["normalization"] = (time.perf_counter() - t0) * 1000.0

    # 2. Red-flag emergency screening on ORIGINAL text BEFORE retrieval/generation
    t0 = time.perf_counter()
    screener = get_red_flag_screener()
    rf = screener.screen(query_text, enabled=red_flag_enabled)
    stage_ms["red_flag"] = (time.perf_counter() - t0) * 1000.0

    if rf.triggered:
        total_ms = (time.perf_counter() - t_total_start) * 1000.0
        cat_text = ", ".join(rf.matched_labels)
        msg = f"{rf.escalation_message}\n\n{rf.emergency_contacts_note}"
        return PipelineRunOutput(
            query_text=query_text,
            normalized_text=norm.normalized_text,
            language=norm.detected_language,
            config_id=config_id,
            red_flag_triggered=True,
            red_flag_categories=rf.matched_categories,
            response_text=msg,
            response_mode="Emergency escalation",
            workflow_outcome="escalated",
            coverage_status="escalated",
            citations=[],
            passages=[],
            claims=[],
            abstention_triggered=False,
            abstention_reasons=[],
            unsupported_claim_index=None,
            confidence_explanation=(
                f"Red-flag rule-based emergency screen triggered ({cat_text}). "
                "Normal retrieval and generation were bypassed immediately to avoid delaying urgent care. "
                "This screening is NOT a medical diagnosis."
            ),
            revision_count=0,
            total_latency_ms=total_ms,
            stage_latencies_ms=stage_ms,
        )

    # Combine query with reviewed/uncorrected image description ONLY after red-flag check
    retrieval_query = norm.retrieval_text
    if image_description:
        retrieval_query = f"{retrieval_query}\nVisual context (uncertain): {image_description}"

    # 3. Hybrid Retrieval (local corpus + live NIH MedlinePlus & PubMed when enabled)
    t0 = time.perf_counter()
    retriever = get_retriever()
    local_passages = retriever.retrieve(retrieval_query, config_id=config_id)
    live_passages: list[PassageCandidate] = []
    use_live = allow_live_web and config_id != "C0" and get_settings().enable_live_web_sources
    if use_live:
        relevant_local = filter_relevant_local_passages(norm.retrieval_text, local_passages)
        live_passages = fetch_live_medical_evidence(norm.retrieval_text, max_per_source=4)
        # Put strictly matching curated local sources FIRST, then diverse interleaved live sources
        evidence_pool = (relevant_local[:3] + live_passages)[:12]
        passages = evidence_pool
    else:
        evidence_pool = local_passages
        passages = local_passages
    for rank_i, p in enumerate(passages, start=1):
        p.rank = rank_i
    stage_ms["retrieval"] = (time.perf_counter() - t0) * 1000.0

    # 4. Response Generation (C0-C7, incl. C5 Researcher/Resolver and C7 Self-Consistency)
    t0 = time.perf_counter()
    generator = get_generator()
    gen = generator.generate(
        query=norm.retrieval_text,
        passages=passages,
        config_id=config_id,
        image_desc=image_description,
    )
    stage_ms["generation"] = (time.perf_counter() - t0) * 1000.0

    # 5. Atomic Claim Extraction
    t0 = time.perf_counter()
    claims = extract_atomic_claims(gen.response_text)
    stage_ms["claim_extraction"] = (time.perf_counter() - t0) * 1000.0

    # 6. NLI Verification (run on all configs for audit scoring; gate enforced on C4-C7)
    t0 = time.perf_counter()
    nli = get_nli_verifier()
    for c in claims:
        nv = nli.verify_claim(c.claim_text, c.claim_type, passages, c.supporting_passage_ids)
        c.entailment_score = nv.entailment_score
        c.contradiction_score = nv.contradiction_score
        c.verdict = nv.verdict
        if not c.supporting_passage_ids and nv.best_passage_id:
            c.supporting_passage_ids = [nv.best_passage_id]
        if config_id in {"C4", "C5", "C6", "C7"} and nv.verdict == "contradicted":
            c.action_taken = "revised"
    stage_ms["nli_verification"] = (time.perf_counter() - t0) * 1000.0

    # 7. Knowledge-Graph Verification (enforced in C6; logged as checked or skipped)
    t0 = time.perf_counter()
    kg_enabled = config_id == "C6"
    kg = get_knowledge_graph()
    for c in claims:
        kgr = kg.check_claim(c.claim_text, query_context=f"{norm.retrieval_text} {image_description or ''}")
        c.kg_status = kgr.overall_status
        c.kg_checks = kgr.checks
        if kg_enabled and kgr.has_serious_conflict and c.verdict == "supported":
            c.verdict = "contradicted"
            c.action_taken = "revised"
    stage_ms["kg_verification"] = (time.perf_counter() - t0) * 1000.0

    # 8. Selective Abstention Gate
    t0 = time.perf_counter()
    external_llm_used = bool(
        gen.backend_used and not gen.backend_used.startswith("local_grounded") and not gen.used_fallback
    )
    decision = decide_abstention(
        claims=claims,
        passages=passages,
        config_id=config_id,
        response_text=gen.response_text,
        image_too_uncertain=image_too_uncertain,
        query_is_image_only=bool(image_description and len(norm.normalized_text.split()) <= 3),
        revision_count=gen.revision_count,
        kg_enabled=kg_enabled,
        external_llm_used=external_llm_used,
        generator_backend=gen.backend_used,
    )
    final_text = ABSTENTION_MESSAGE if decision.abstain else gen.response_text
    stage_ms["abstention"] = (time.perf_counter() - t0) * 1000.0

    # Keep ONLY passages actually cited by the generated response as displayed evidence sources
    # (never dump unrelated static local passages under "Sources Used").
    if decision.abstain or config_id == "C0":
        used_passages: list[PassageCandidate] = []
    elif allow_live_web or external_llm_used:
        cited_ids = set(re.findall(r"\[([PMER]\d{3})\]", final_text))
        used_passages = [p for p in passages if p.passage_id in cited_ids]
        for idx, p in enumerate(used_passages, start=1):
            p.rank = idx
    else:
        used_passages = passages

    total_ms = (time.perf_counter() - t_total_start) * 1000.0
    return PipelineRunOutput(
        query_text=query_text,
        normalized_text=norm.normalized_text,
        language=norm.detected_language,
        config_id=config_id,
        red_flag_triggered=False,
        red_flag_categories=[],
        response_text=final_text,
        response_mode=decision.response_mode,
        workflow_outcome=decision.workflow_outcome,
        coverage_status=decision.coverage_status,
        citations=[] if decision.abstain else gen.citations,
        passages=used_passages,
        claims=claims,
        abstention_triggered=decision.abstain,
        abstention_reasons=decision.reasons,
        unsupported_claim_index=decision.unsupported_claim_index,
        confidence_explanation=decision.confidence_explanation,
        revision_count=gen.revision_count,
        total_latency_ms=total_ms,
        stage_latencies_ms=stage_ms,
        generator_backend=gen.backend_used,
        llm_fallback_used=gen.used_fallback,
        llm_fallback_reason=gen.fallback_reason,
    )


def execute_and_persist_query(
    query: Query,
    config_id: str | None = None,
    image_condition: str | None = None,
) -> PipelineRunOutput:
    """Runs the pipeline for a persisted Query row and atomically stores all derived Django models."""
    active_cfg = config_id or query.config_id or "C6"
    query.config_id = active_cfg

    img_desc: str | None = None
    img_uncertain = False
    img: ImageRecord | None = ImageRecord.objects.filter(query=query).first()
    if img and img.deleted_at is None:
        cond = image_condition or query.image_condition
        if cond == "text_only":
            img_desc = None
        elif cond == "reviewed_vlm" and img.reviewed_description:
            img_desc = img.reviewed_description
        else:
            img_desc = img.generated_description
            cond = "uncorrected_vlm"
        query.image_condition = cond
        img_uncertain = (
            "low" in (img.uncertainty_note or "").lower()
            or "overexposed" in (img_desc or "").lower()
            or "unusually dark" in (img_desc or "").lower()
        )

    out = run_pipeline_memory(
        query_text=query.original_text,
        requested_language=query.requested_language,
        config_id=active_cfg,
        image_description=img_desc,
        image_too_uncertain=img_uncertain,
    )

    with transaction.atomic():
        query.normalized_text = out.normalized_text
        query.language = out.language
        query.status = "completed"
        query.save(
            update_fields=["config_id", "image_condition", "normalized_text", "language", "status"]
        )

        # Clear prior outputs if re-run
        RetrievedPassage.objects.filter(query=query).delete()
        ResponseRecord.objects.filter(query=query).delete()

        if out.passages:
            RetrievedPassage.objects.bulk_create(
                [
                    RetrievedPassage(
                        query=query,
                        source_id=p.source_id,
                        passage_id=p.passage_id,
                        source_title=p.source_title,
                        source_type=p.source_type,
                        source_url=p.source_url,
                        passage_text=p.passage_text,
                        dense_score=round(float(p.dense_score), 6),
                        bm25_score=round(float(p.bm25_score), 6),
                        rrf_score=round(float(p.rrf_score), 6),
                        rerank_score=round(float(p.rerank_score), 6),
                        rank=p.rank,
                    )
                    for p in out.passages
                ]
            )

        resp = ResponseRecord.objects.create(
            query=query,
            response_text=out.response_text,
            response_mode=out.response_mode,
            workflow_outcome=out.workflow_outcome,
            citation_list=out.citations,
            coverage_status=out.coverage_status,
            confidence_explanation=out.confidence_explanation,
            revision_count=out.revision_count,
        )

        for c in out.claims:
            claim_row = ClaimRecord.objects.create(
                query=query,
                response=resp,
                claim_text=c.claim_text,
                claim_type=c.claim_type,
                weight=c.weight,
                supporting_passage_ids=c.supporting_passage_ids,
                entailment_score=c.entailment_score,
                contradiction_score=c.contradiction_score,
                kg_status=c.kg_status,
                verdict=c.verdict,
                action_taken=c.action_taken,
            )
            if c.kg_checks:
                KnowledgeGraphCheck.objects.bulk_create(
                    [
                        KnowledgeGraphCheck(
                            claim=claim_row,
                            linked_entities=ch.get("linked_entities", []),
                            relation=ch.get("relation", "none"),
                            graph_status=ch.get("graph_status", "unmapped"),
                            conflict_details=ch.get("conflict_details", ""),
                        )
                        for ch in c.kg_checks
                    ]
                )

        write_audit_log(
            query=query,
            original_text=query.original_text,
            configuration=active_cfg,
            latency_ms=out.total_latency_ms,
            stage_latencies_ms=out.stage_latencies_ms,
            red_flag_triggered=out.red_flag_triggered,
            red_flag_categories=out.red_flag_categories,
            abstention_triggered=out.abstention_triggered,
            abstention_reasons=out.abstention_reasons,
            unsupported_claim_index=out.unsupported_claim_index,
            generator_backend=out.generator_backend,
            llm_fallback_used=out.llm_fallback_used,
            llm_fallback_reason=out.llm_fallback_reason,
        )

    return out
