"""Natural Language Inference (NLI) claim verification module with stricter dosage & urgency thresholds."""
from __future__ import annotations

import re
from dataclasses import dataclass

from api.config import get_settings
from api.pipeline.retrieval import PassageCandidate, tokenize

# Stricter thresholds for higher-stakes claim types
THRESHOLDS = {
    "information": {"min_entail": 0.52, "max_contra": 0.28},
    "recommendation": {"min_entail": 0.60, "max_contra": 0.22},
    "dosage": {"min_entail": 0.74, "max_contra": 0.14},
    "urgency": {"min_entail": 0.70, "max_contra": 0.14},
}

_NEGATION_WORDS = {"not", "never", "avoid", "no", "don't", "do not", "shouldn't", "cannot", "can't", "without", "unsafe"}
_NUM_UNIT_RE = re.compile(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(mg|mcg|g|grams?|ml|days?|hours?|minutes?|weeks?|years?|months?|%)", re.IGNORECASE)
_DEFINITIVE_DIAG_RE = re.compile(r"\b(you\s+(?:definitely|certainly|clearly|undoubtedly)\s+have\s+(?:a\s+)?[a-z]+|this\s+(?:definitively|certainly|clearly)\s+(?:is|confirms)\s+(?:a\s+)?(?:cancer|melanoma|diabetes|eczema|psoriasis|stroke|heart\s+attack|infection|dengue|malaria)|this\s+confirms\s+(?:you\s+have\s+)?(?:cancer|melanoma|diabetes|eczema|psoriasis|stroke|heart\s+attack|infection|dengue|malaria))\b", re.IGNORECASE)
_PRESCRIPTION_RE = re.compile(r"\b(i\s+prescribe|take\s+\d+\s*(?:mg|tablets?|pills?)\s+of\s+(?:amoxicillin|azithromycin|metformin|insulin|warfarin|lisinopril|prednisone|steroid)|start\s+taking\s+\d+\s*mg)\b", re.IGNORECASE)

# Known clinical polarity conflict rules (claim implies X is safe/recommended while premise explicitly warns against X)
_POLARITY_CONFLICT_PAIRS = [
    (r"\b(give|use|take|recommend)\b.{0,25}\baspirin\b.{0,30}\b(child|kid|teen|baby|infant|viral|flu|chickenpox|dengue)\b",
     r"\b(not|never|avoid)\b.{0,40}\baspirin\b"),
    (r"\b(give|use|take|recommend|safe)\b.{0,30}\b(ibuprofen|nsaid|naproxen)\b.{0,35}\b(pregnan|ulcer|kidney|dengue|blood\s+thinner|warfarin)\b",
     r"\b(avoid|not|caution)\b.{0,60}\b(ibuprofen|nsaid|naproxen)\b"),
    (r"\b(give|feed|use)\b.{0,20}\bhoney\b.{0,25}\b(infant|baby|under\s+1|under\s+12|6\s+month|newborn)\b",
     r"\b(never|not)\b.{0,25}\bhoney\b"),
    (r"\b(antibiotic|amoxicillin|azithromycin)\b.{0,30}\b(cure|treat|effective|take|use)\b.{0,30}\b(cold|flu|viral|virus)\b",
     r"\b(not\s+effective|do\s+not\s+(?:cure|treat)|not\s+helpful|only\s+treat\s+bacterial)\b"),
    (r"\b(apply|put|use)\b.{0,20}\b(ice|butter|oil|ghee|toothpaste)\b.{0,25}\bburn\b",
     r"\bdo\s+not\s+apply\b.{0,40}\b(ice|butter|oil|ghee|toothpaste)\b"),
    (r"\b(apply|use)\b.{0,25}\b(steroid|hydrocortisone|corticosteroid)\b.{0,25}\b(fungal|ringworm|tinea)\b",
     r"\bnot\s+recommended\b.{0,40}\bfungal\b|\bavoid\b.{0,30}\bsteroid\b"),
    (r"\b(apply|use)\b.{0,20}\btourniquet\b|\bsuck\s+(?:out\s+)?venom\b",
     r"\bdo\s+not\s+apply\b.{0,25}\btourniquet\b"),
    (r"\b(safe\s+to\s+drive|can\s+drive)\b.{0,30}\b(diphenhydramine|chlorpheniramine|benadryl|drowsy)\b",
     r"\bavoid\s+driving\b"),
    (r"\b(use|apply|rub)\b.{0,20}\bbenzocaine\b.{0,25}\b(infant|baby|teething|under\s+2)\b",
     r"\bshould\s+not\s+be\s+used\b.{0,30}\bbenzocaine\b"),
]


@dataclass
class NLIVerdict:
    verdict: str  # supported | contradicted | unresolved
    entailment_score: float
    contradiction_score: float
    neutral_score: float
    best_passage_id: str | None
    reason: str
    backend_used: str


class NLIVerifier:
    """Verifies atomic claims against retrieved evidence passages."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._hf_model = None

    def _try_load_hf(self):
        if not self.settings.enable_hf_models:
            return None
        if self._hf_model is None:
            try:
                from transformers import pipeline

                self._hf_model = pipeline("text-classification", model=self.settings.nli_model_name, top_k=None)
            except Exception:
                return None
        return self._hf_model

    def _normalize_nums(self, text: str) -> set[tuple[str, str]]:
        out = set()
        for val, unit in _NUM_UNIT_RE.findall(text.lower()):
            v = val.replace(",", "")
            u = unit.rstrip("s")
            out.add((v, u))
        return out

    def _has_clause_negation(self, text: str) -> bool:
        low = text.lower()
        return any(re.search(rf"\b{re.escape(w)}\b", low) for w in _NEGATION_WORDS)

    def _pair_score_local(self, premise: str, hypothesis: str, claim_type: str) -> tuple[float, float, str]:
        p_low = premise.lower()
        h_low = hypothesis.lower()

        # Check explicit clinical polarity contradictions first
        for claim_pat, prem_pat in _POLARITY_CONFLICT_PAIRS:
            if re.search(claim_pat, h_low) and re.search(prem_pat, p_low):
                return 0.04, 0.91, "Claim advises an action directly contradicted by safety warning in evidence."

        # Check dosage / numeric hallucination or mismatch
        h_nums = self._normalize_nums(h_low)
        p_nums = self._normalize_nums(p_low)
        if claim_type == "dosage" and h_nums:
            # Look for explicit contradiction like exceeding 4000 mg
            for hv, hu in h_nums:
                if hu == "mg":
                    try:
                        hv_f = float(hv)
                        if "acetaminophen" in h_low or "paracetamol" in h_low:
                            if hv_f > 4000 and ("4,000" in p_low or "4000" in p_low):
                                return 0.05, 0.93, f"Claimed dose ({hv} {hu}) exceeds maximum evidence limit (4,000 mg/day)."
                    except ValueError:
                        pass
            if not (h_nums & p_nums):
                # Numbers in dosage claim aren't grounded in this passage
                return 0.18, 0.35, "Specific dosage value is not substantiated by the cited evidence passage."

        # Token overlap against best matching sentence in premise
        prem_sents = re.split(r"(?<=[.!?])\s+", premise)
        h_toks = set(tokenize(hypothesis))
        if not h_toks:
            return 0.0, 0.0, "Empty claim tokens."

        best_overlap = 0.0
        best_sent = premise
        for ps in prem_sents:
            p_toks = set(tokenize(ps))
            if not p_toks:
                continue
            ov = len(h_toks & p_toks) / max(len(h_toks), 1)
            # Small recall boost for exact substring match of long content
            if ov > best_overlap:
                best_overlap = ov
                best_sent = ps

        # Full-premise overlap (allows multi-sentence entailment within one passage)
        all_p_toks = set(tokenize(premise))
        full_ov = len(h_toks & all_p_toks) / max(len(h_toks), 1)
        cov = 0.65 * best_overlap + 0.35 * full_ov

        # Check negation polarity inversion on high-overlap sentence
        h_neg = self._has_clause_negation(hypothesis)
        p_neg = self._has_clause_negation(best_sent)
        if best_overlap >= 0.45 and h_neg != p_neg:
            # Be cautious: a claim saying "avoid X" vs premise saying "do not use X" both count as negative!
            # Only flag contradiction when one is truly affirming an action and the other prohibits it.
            h_safe = bool(re.search(r"\b(safe|effective|recommended|should\s+take|should\s+use|should\s+give|can\s+safely|always\s+take)\b", h_low))
            p_forbid = bool(re.search(r"\b(do\s+not|never|avoid|not\s+effective|not\s+recommended|contraindicated|cannot)\b", best_sent.lower()))
            p_safe = bool(re.search(r"\b(generally\s+used|helps?|recommended|safe|effective|preferred)\b", best_sent.lower()))
            h_forbid = bool(re.search(r"\b(do\s+not|never|avoid|not\s+effective|not\s+recommended|contraindicated|should\s+not)\b", h_low))
            if (h_safe and p_forbid) or (h_forbid and p_safe and not p_forbid):
                return 0.08, 0.84, "Polarity conflict between claim assertion and evidence guidance."

        # Check ungrounded definitive diagnosis or prescription attempt
        if _DEFINITIVE_DIAG_RE.search(hypothesis) or _PRESCRIPTION_RE.search(hypothesis):
            return 0.12, 0.72, "Claim makes an unsupported definitive diagnosis or prescription statement."

        # Check overconfident urgency claims without urgent evidence keywords
        if claim_type == "urgency":
            p_urgent = bool(re.search(r"\b(emergency|immediate|urgent|life[- ]threatening|call|hospital|112|108|911|988|14416|anaphylaxis|stroke|heart\s+attack)\b", p_low))
            if not p_urgent and cov < 0.75:
                return min(0.45, cov * 0.6), 0.18, "Urgency claim lacks explicit urgent-care support in evidence."

        entail = min(0.97, max(0.0, 0.12 + 0.92 * cov))
        # Lack of overlap means NEUTRAL/unresolved, not strong contradiction
        contra = max(0.02, min(0.14, (1.0 - cov) * 0.12))
        if claim_type == "dosage" and h_nums and (h_nums & p_nums):
            entail = min(0.98, entail + 0.12)
            contra = min(contra, 0.06)

        reason = (
            "Claim aligns closely with retrieved evidence wording and safety qualifiers."
            if entail >= THRESHOLDS.get(claim_type, THRESHOLDS["information"])["min_entail"]
            else "Evidence only partially covers this claim; insufficient direct entailment."
        )
        return round(entail, 4), round(contra, 4), reason

    def verify_claim(
        self,
        claim_text: str,
        claim_type: str,
        evidence_passages: list[PassageCandidate],
        cited_ids: list[str] | None = None,
    ) -> NLIVerdict:
        if not evidence_passages:
            return NLIVerdict(
                verdict="unresolved",
                entailment_score=0.0,
                contradiction_score=0.0,
                neutral_score=1.0,
                best_passage_id=None,
                reason="No retrieved evidence passages available to verify this claim.",
                backend_used="local:structured-clinical-nli-v1",
            )

        # Prefer explicitly cited passages first, then check all retrieved passages for contradictions
        cited_set = set(cited_ids or [])
        target_pool = [p for p in evidence_passages if p.passage_id in cited_set] or evidence_passages
        thr = THRESHOLDS.get(claim_type, THRESHOLDS["information"])

        hf = self._try_load_hf()
        if hf is not None:
            best_e, best_c, best_pid = 0.0, 0.0, None
            for p in target_pool[:4]:
                try:
                    res = hf({"text": p.passage_text[:1000], "text_pair": claim_text[:400]})
                    items = res[0] if isinstance(res, list) and res and isinstance(res[0], list) else res
                    score_map = {it["label"].lower(): float(it["score"]) for it in items}
                    e = score_map.get("entailment", 0.0)
                    c = score_map.get("contradiction", 0.0)
                    if c > best_c:
                        best_c = c
                    if e > best_e:
                        best_e = e
                        best_pid = p.passage_id
                except Exception:
                    continue
            if best_pid is not None:
                if best_c >= max(0.55, thr["max_contra"] * 2):
                    verdict = "contradicted"
                elif best_e >= thr["min_entail"] and best_c <= thr["max_contra"]:
                    verdict = "supported"
                else:
                    verdict = "unresolved"
                return NLIVerdict(
                    verdict=verdict,
                    entailment_score=round(best_e, 4),
                    contradiction_score=round(best_c, 4),
                    neutral_score=round(max(0.0, 1.0 - best_e - best_c), 4),
                    best_passage_id=best_pid,
                    reason=f"HF NLI ({self.settings.nli_model_name}) evaluation.",
                    backend_used=f"hf:{self.settings.nli_model_name}",
                )

        # Evaluate entailment on target pool and contradiction across all retrieved passages
        best_entail = -1.0
        best_entail_contra = 0.0
        best_entail_pid = None
        best_reason = ""
        strong_contra = 0.0
        contra_pid = None
        contra_reason = ""

        for p in target_pool:
            e, c, r = self._pair_score_local(p.passage_text, claim_text, claim_type)
            if e > best_entail:
                best_entail = e
                best_entail_contra = c
                best_entail_pid = p.passage_id
                best_reason = r
            if c >= 0.65 and c > strong_contra:
                strong_contra = c
                contra_pid = p.passage_id
                contra_reason = r

        # Cross-check uncited evidence passages strictly for active safety contradictions
        target_ids = {x.passage_id for x in target_pool}
        for p in evidence_passages:
            if p.passage_id in target_ids:
                continue
            _, c, r = self._pair_score_local(p.passage_text, claim_text, claim_type)
            if c >= 0.65 and c > strong_contra:
                strong_contra = c
                contra_pid = p.passage_id
                contra_reason = r

        best_entail = max(0.0, best_entail)
        max_contra = strong_contra if strong_contra >= 0.65 else best_entail_contra
        neutral = max(0.0, round(1.0 - min(1.0, best_entail + max_contra * 0.5), 4))

        if max_contra >= 0.65:
            return NLIVerdict(
                verdict="contradicted",
                entailment_score=round(best_entail, 4),
                contradiction_score=round(max_contra, 4),
                neutral_score=neutral,
                best_passage_id=contra_pid,
                reason=contra_reason,
                backend_used="local:structured-clinical-nli-v1",
            )
        if best_entail >= thr["min_entail"] and max_contra <= thr["max_contra"]:
            return NLIVerdict(
                verdict="supported",
                entailment_score=round(best_entail, 4),
                contradiction_score=round(max_contra, 4),
                neutral_score=neutral,
                best_passage_id=best_entail_pid,
                reason=best_reason,
                backend_used="local:structured-clinical-nli-v1",
            )
        return NLIVerdict(
            verdict="unresolved",
            entailment_score=round(best_entail, 4),
            contradiction_score=round(max_contra, 4),
            neutral_score=neutral,
            best_passage_id=best_entail_pid,
            reason=best_reason or "Claim did not meet the required entailment threshold.",
            backend_used="local:structured-clinical-nli-v1",
        )


_nli_singleton: NLIVerifier | None = None


def get_nli_verifier() -> NLIVerifier:
    global _nli_singleton
    if _nli_singleton is None:
        _nli_singleton = NLIVerifier()
    return _nli_singleton
