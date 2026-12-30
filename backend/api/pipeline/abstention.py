"""Selective abstention engine and final response label classifier."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from api.pipeline.claims import ExtractedClaim
from api.pipeline.retrieval import PassageCandidate

ABSTENTION_MESSAGE = (
    "I could not verify enough reliable evidence to answer this safely. "
    "Please consult a qualified healthcare professional."
)

_DIAG_OR_RX_RE = re.compile(
    r"\b(you\s+(?:definitely|certainly|clearly|undoubtedly)\s+have\s+[a-z]+"
    r"|i\s+(?:can\s+)?diagnose\s+you"
    r"|i\s+prescribe\b"
    r"|your\s+diagnosis\s+is\b"
    r"|this\s+(?:definitively|certainly)\s+confirms\b)",
    re.IGNORECASE,
)


def _attempts_diagnosis_or_rx(text: str) -> bool:
    for m in _DIAG_OR_RX_RE.finditer(text):
        prefix = text[max(0, m.start() - 18) : m.start()].lower()
        if re.search(r"\b(if|unless|when|whether|cannot|can't|do\s+not|don't|never|not)\s*$", prefix.strip()):
            continue
        return True
    return False


@dataclass
class AbstentionDecision:
    abstain: bool
    reasons: list[str] = field(default_factory=list)
    response_mode: str = "Supported"  # Exact required label
    workflow_outcome: str = "answered"  # answered | escalated | revised | abstained
    coverage_status: str = "substantive"  # substantive | abstained | escalated
    unsupported_claim_index: float | None = None
    confidence_explanation: str = ""


def compute_unsupported_claim_index(claims: list[ExtractedClaim]) -> float | None:
    """Computes H_w = sum(s(c) * u(c)) / sum(s(c)), where u(c)=1 if claim lacks sufficient support."""
    total_w = sum(c.weight for c in claims)
    if total_w == 0:
        return None
    unsupported_w = sum(c.weight for c in claims if c.verdict != "supported")
    return round(unsupported_w / total_w, 4)


def decide_abstention(
    claims: list[ExtractedClaim],
    passages: list[PassageCandidate],
    config_id: str,
    response_text: str,
    image_too_uncertain: bool = False,
    query_is_image_only: bool = False,
    revision_count: int = 0,
    kg_enabled: bool = True,
    external_llm_used: bool = False,
    generator_backend: str = "",
) -> AbstentionDecision:
    # Configs C0–C3 do not run selective abstention / verification gates
    if config_id in {"C0", "C1", "C2", "C3"}:
        return AbstentionDecision(
            abstain=False,
            response_mode="Unresolved",
            workflow_outcome="answered",
            coverage_status="substantive",
            unsupported_claim_index=compute_unsupported_claim_index(claims),
            confidence_explanation=(
                f"Baseline configuration {config_id} skips claim-level NLI/KG verification and selective abstention. "
                "Interpret output cautiously and verify with a licensed clinician."
            ),
        )

    reasons: list[str] = []

    # 1. Insufficient retrieval evidence (skip when an external LLM answered directly beyond the local corpus)
    if not passages and not external_llm_used:
        reasons.append("Retrieval returned no supporting evidence passages.")
    elif passages and not external_llm_used:
        top = passages[0]
        top_score = max(top.rerank_score, top.dense_score, min(1.0, top.bm25_score / 10.0))
        if top_score < 0.24:
            reasons.append("Top retrieved evidence relevance score is too low for safe synthesis.")

    # 2. Image description too uncertain without text symptom context
    if image_too_uncertain and query_is_image_only:
        reasons.append("Uploaded image quality is too uncertain and lacks accompanying text description.")

    # 3. Model attempts diagnosis or prescription
    if _attempts_diagnosis_or_rx(response_text):
        reasons.append("Draft response attempted a direct diagnosis or personalized prescription.")

    if not claims and not external_llm_used:
        reasons.append("No verifiable atomic claims could be extracted.")

    # 4. Serious KG conflict remaining
    serious_kg = [
        c for c in claims
        if kg_enabled and c.kg_status == "conflicting" and c.action_taken != "removed"
    ]
    if serious_kg:
        reasons.append("Serious biomedical knowledge-graph conflict remained unresolved.")

    # 5. Unresolved dosage conflict (only abstain on unverified dosage for local extractive mode;
    # external LLM dosage contradictions still strictly abstain)
    dosage_bad = [
        c for c in claims
        if c.claim_type == "dosage"
        and (c.verdict == "contradicted" or (not external_llm_used and c.verdict == "unresolved"))
        and c.action_taken != "removed"
    ]
    if dosage_bad:
        reasons.append("An unverified or conflicting dosage claim remained after verification.")

    # 6. Unverified urgency claim
    urgency_bad = [
        c for c in claims
        if c.claim_type == "urgency" and c.verdict == "contradicted" and c.action_taken != "removed"
    ]
    if urgency_bad:
        reasons.append("An urgency claim contradicted retrieved evidence.")

    # 7. Overall contradiction or low retained clinical support
    active_claims = [c for c in claims if c.action_taken != "removed"]
    supported_count = sum(1 for c in active_claims if c.verdict == "supported")
    contradicted_count = sum(1 for c in active_claims if c.verdict == "contradicted")
    support_ratio = supported_count / max(len(active_claims), 1)

    if contradicted_count > 0 and len(active_claims) <= 2:
        reasons.append("Contradicted claims represent too large a share of the response.")
    if not external_llm_used and active_claims and support_ratio < 0.45:
        reasons.append(f"Too little clinical content is directly supported ({supported_count}/{len(active_claims)} claims).")

    hw = compute_unsupported_claim_index(active_claims or claims)

    if reasons:
        return AbstentionDecision(
            abstain=True,
            reasons=reasons,
            response_mode="Abstained",
            workflow_outcome="abstained",
            coverage_status="abstained",
            unsupported_claim_index=hw,
            confidence_explanation=(
                "Selective abstention triggered to prevent potentially unsafe or unsupported health guidance: "
                + " ".join(reasons)
            ),
        )

    # Determine final response label from exact allowed set
    if contradicted_count > 0:
        mode = "Contradicted"
    elif supported_count == len(active_claims):
        mode = "Supported"
    elif supported_count >= 1:
        mode = "Partially supported"
    else:
        mode = "Unresolved"

    outcome = "revised" if revision_count > 0 else "answered"
    hw_str = f"{hw:.3f}" if hw is not None else "n/a"
    if external_llm_used and generator_backend:
        explanation = (
            f"Generated by {generator_backend} and screened against safety contradictions and knowledge-graph rules. "
            f"{supported_count}/{len(active_claims)} claims directly matched passages in the local reference corpus "
            f"(H_w = {hw_str}). Preliminary information only—not a medical diagnosis."
        )
    else:
        explanation = (
            f"{supported_count}/{len(active_claims)} retained atomic claims met NLI entailment thresholds "
            f"(weighted unsupported index H_w = {hw_str}). "
            + (f"Knowledge-graph verification active with {revision_count} revision cycle(s). " if kg_enabled else "")
            + "Preliminary information only—not a medical diagnosis."
        )
    return AbstentionDecision(
        abstain=False,
        reasons=[],
        response_mode=mode,
        workflow_outcome=outcome,
        coverage_status="substantive",
        unsupported_claim_index=hw,
        confidence_explanation=explanation,
    )
