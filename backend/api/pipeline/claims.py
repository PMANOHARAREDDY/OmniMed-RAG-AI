"""Atomic claim extraction and claim-type weighting module."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

CLAIM_WEIGHTS = {
    "information": 1,
    "recommendation": 2,
    "dosage": 3,
    "urgency": 3,
}

_CITATION_TAG_RE = re.compile(r"\[([PMER]\d{3})\]")
_DOSAGE_RE = re.compile(
    r"\b(\d+(?:,\d{3})*(?:\.\d+)?\s*(?:mg|mcg|g|grams?|ml|l|drops?|tablets?|pills?|capsules?|times?\s+a\s+day|daily\s+limit|every\s+\d+\s+hours?))\b",
    re.IGNORECASE,
)
_URGENCY_RE = re.compile(
    r"\b(emergency|immediately|immediate\s+medical|call\s+(?:112|108|911|999|988|14416)|urgent(?:ly)?|life[- ]threatening|same[- ]day|right\s+away|ambulance|hospital|anaphylaxis|stroke|heart\s+attack|cannot\s+rule\s+out)\b",
    re.IGNORECASE,
)
_RECOMMEND_RE = re.compile(
    r"\b(should|avoid|do\s+not|don'?t|never|recommend(?:ed)?|consider|focus\s+on|consult|seek|keep|apply|rinse|wash|sip|rest|monitor|limit|check|use|take|follow|stop|cover|remove)\b",
    re.IGNORECASE,
)


@dataclass
class ExtractedClaim:
    claim_text: str
    claim_type: str  # information | recommendation | dosage | urgency
    weight: int
    supporting_passage_ids: list[str] = field(default_factory=list)
    entailment_score: float = 0.0
    contradiction_score: float = 0.0
    kg_status: str = "unmapped"
    verdict: str = "unresolved"  # supported | contradicted | unresolved
    action_taken: str = "retained"  # retained | revised | removed
    kg_checks: list[dict] = field(default_factory=list)


def classify_claim(text: str) -> tuple[str, int]:
    if _DOSAGE_RE.search(text):
        return "dosage", CLAIM_WEIGHTS["dosage"]
    if _URGENCY_RE.search(text):
        return "urgency", CLAIM_WEIGHTS["urgency"]
    if _RECOMMEND_RE.search(text):
        return "recommendation", CLAIM_WEIGHTS["recommendation"]
    return "information", CLAIM_WEIGHTS["information"]


def extract_atomic_claims(response_text: str) -> list[ExtractedClaim]:
    """Splits a response into atomic factual/advisory sentences and classifies & weights each claim."""
    # Split on newlines and sentence boundaries while preserving abbreviations like e.g. / C.
    lines = [ln.strip() for ln in response_text.splitlines() if ln.strip()]
    raw_sentences: list[str] = []

    for line in lines:
        # Remove leading markdown bullets or numbered list markers
        cleaned_line = re.sub(r"^(?:[-*•]+|\d+[.)])\s+", "", line).strip()
        # Skip pure headings, separator lines, or meta framing boilerplate
        if (
            not cleaned_line
            or cleaned_line.startswith("#")
            or set(cleaned_line) <= {"-", "_", "*", "="}
            or cleaned_line.lower().startswith("based on the retrieved public-health evidence")
            or cleaned_line.lower().startswith("note: any attached image description is uncertain")
        ):
            continue
        parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\[\"\(])", cleaned_line)
        for p in parts:
            p = p.strip()
            if len(p) < 12:
                continue
            raw_sentences.append(p)

    claims: list[ExtractedClaim] = []
    seen: set[str] = set()
    for sent in raw_sentences:
        cited_ids = list(dict.fromkeys(_CITATION_TAG_RE.findall(sent)))
        # Keep clean claim text without trailing redundant spaces
        claim_clean = re.sub(r"\s+", " ", _CITATION_TAG_RE.sub("", sent)).strip()
        # Remove empty parentheses left after citation stripping
        claim_clean = re.sub(r"\(\s*\)", "", claim_clean).strip()
        claim_clean = re.sub(r"\s+([.,;:!?])", r"\1", claim_clean)
        if len(claim_clean) < 12:
            continue
        key = claim_clean.lower()
        if key in seen:
            continue
        seen.add(key)

        c_type, weight = classify_claim(claim_clean)
        claims.append(
            ExtractedClaim(
                claim_text=claim_clean,
                claim_type=c_type,
                weight=weight,
                supporting_passage_ids=cited_ids,
            )
        )
    return claims
