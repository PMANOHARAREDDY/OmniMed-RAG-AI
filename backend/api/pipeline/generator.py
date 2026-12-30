"""Evidence-grounded response generation module supporting C0-C7, C5 Researcher/Resolver, and C7 Self-Consistency."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from api.config import get_settings
from api.pipeline.claims import extract_atomic_claims
from api.pipeline.knowledge_graph import get_knowledge_graph
from api.pipeline.llm_providers import LLMCallResult, generate_with_llm
from api.pipeline.nli import get_nli_verifier
from api.pipeline.retrieval import PassageCandidate, tokenize


@dataclass
class GenerationResult:
    response_text: str
    citations: list[dict] = field(default_factory=list)
    revision_count: int = 0
    strategy: str = "grounded_synthesis"
    researcher_notes: list[str] = field(default_factory=list)
    backend_used: str = "local_grounded:grounded-evidence-synthesizer-v1"
    used_fallback: bool = False
    fallback_reason: str | None = None


def _split_evidence_sentences(text: str) -> list[str]:
    sents = re.split(r"(?<=[.!?])\s+", text.strip())
    return [s.strip() for s in sents if len(s.strip()) >= 18]


def _pick_relevant_sentences(query: str, passages: list[PassageCandidate], max_sents: int = 6) -> list[tuple[str, PassageCandidate]]:
    q_toks = set(tokenize(query))
    scored: list[tuple[float, str, PassageCandidate]] = []
    for p_rank, p in enumerate(passages[:4]):
        for s_idx, sent in enumerate(_split_evidence_sentences(p.passage_text)):
            s_toks = set(tokenize(sent))
            ov = len(q_toks & s_toks) / max(len(q_toks), 1) if q_toks else 0.0
            # Prioritize safety cautions & professional care guidance slightly
            safety_bonus = 0.12 if re.search(r"\b(avoid|do\s+not|never|emergency|urgent|consult|clinician|cannot|not\s+effective)\b", sent, re.IGNORECASE) else 0.0
            pos_bonus = max(0.0, 0.25 - 0.06 * p_rank - 0.02 * s_idx)
            score = ov * 0.65 + safety_bonus + pos_bonus
            scored.append((score, sent, p))
    scored.sort(key=lambda x: x[0], reverse=True)

    chosen: list[tuple[str, PassageCandidate]] = []
    seen: set[str] = set()
    for _, sent, p in scored:
        key = sent.lower()[:70]
        if key in seen:
            continue
        seen.add(key)
        chosen.append((sent, p))
        if len(chosen) >= max_sents:
            break
    return chosen


def _normalize_citation_tags(text: str) -> str:
    """Splits grouped citations like [M001, E001] or [M001; E002] into [M001] [E001]."""
    def _expand(match: re.Match) -> str:
        tags = re.findall(r"[PMER]\d{3}", match.group(1))
        return " ".join(f"[{t}]" for t in tags) if tags else match.group(0)

    return re.sub(
        r"\[([PMER]\d{3}(?:\s*[,;/]\s*[PMER]\d{3})+)\]",
        _expand,
        text,
    )


def _sanitize_overconfident(sentence: str) -> str:
    """Softens diagnostic or overconfident phrasing while preserving evidence fidelity."""
    out = re.sub(r"\byou\s+(?:definitely|certainly|clearly)\s+have\b", "these features may be discussed with a clinician in relation to", sentence, flags=re.IGNORECASE)
    out = re.sub(r"\bguaranteed\s+to\s+cure\b", "may help manage", out, flags=re.IGNORECASE)
    return out


class ResponseGenerator:
    """Generates strictly cited, cautious, non-diagnostic health information responses."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def _build_prompts(
        self, query: str, passages: list[PassageCandidate], image_desc: str | None
    ) -> tuple[str, str]:
        ev_block = "\n".join(
            f"[{p.passage_id}] ({p.source_title} | {p.source_type}): {p.passage_text}"
            for p in passages[:12]
        )
        img_block = (
            f"\nUncertain user-attached image description (never diagnose from image alone): {image_desc}"
            if image_desc
            else ""
        )
        system_prompt = (
            "You are OmniMed-RAG, a preliminary consumer-health information assistant. "
            "Always answer the user's EXACT question directly and clearly. "
            "Synthesize your answer across MULTIPLE directly relevant provided sources—aim to cite "
            "3 to 5 distinct relevant sources inline (using exact tags like [M001], [E001], [R001], [P001]) "
            "across different points in your response rather than relying on only 1 or 2 sources, "
            "whenever multiple relevant candidates are supplied. "
            "CRITICAL: Only cite passages that genuinely support the point you are making. "
            "Do NOT cite unrelated passages (for example, do not cite honey or cough syrup when answering about milk). "
            "If fewer than 3 passages directly apply, cite only those that do—and if none apply, answer cautiously "
            "with established general health guidance and note that no directly matching retrieved source was cited. "
            "Never diagnose patients, never prescribe, never invent personalized dosages, clearly state "
            "uncertainty, and advise consulting a licensed healthcare professional when appropriate. "
            "Reply in the same language as the user's question (English, Kannada, or code-mixed)."
        )
        user_prompt = (
            f"Question: {query}{img_block}\n\n"
            f"Retrieved Evidence Candidates (aim to synthesize & cite 3–5 distinct relevant sources):\n{ev_block or '(none)'}\n\n"
            "Write a clear, concise response. Put each citation in its own brackets like [M001] [E001] (not [M001, E001]) immediately after the facts it supports."
        )
        return system_prompt, user_prompt

    def _call_external_llm(
        self,
        query: str,
        passages: list[PassageCandidate],
        image_desc: str | None,
        temperature: float | None = None,
    ) -> LLMCallResult:
        system_prompt, user_prompt = self._build_prompts(query, passages, image_desc)
        return generate_with_llm(system_prompt, user_prompt, temperature=temperature)

    def _build_citation_list(self, passages: list[PassageCandidate], text: str) -> list[dict]:
        cited_ids = set(re.findall(r"\[([PMER]\d{3})\]", text))
        if not cited_ids:
            return []
        out = []
        seen = set()
        for p in passages:
            if p.passage_id in cited_ids and p.passage_id not in seen:
                seen.add(p.passage_id)
                out.append(
                    {
                        "passage_id": p.passage_id,
                        "source_id": p.source_id,
                        "source_title": p.source_title,
                        "source_type": p.source_type,
                        "source_url": p.source_url,
                    }
                )
        return out

    def _draft_local_grounded(
        self,
        query: str,
        passages: list[PassageCandidate],
        image_desc: str | None = None,
        max_sents: int = 5,
        add_uncertainty_lead: bool = True,
        fallback_provider: str | None = None,
    ) -> str:
        if not passages:
            return (
                "No retrieved medical evidence passages were available for this question. "
                "Please consult a qualified healthcare professional for reliable guidance."
            )

        selected = _pick_relevant_sentences(query, passages, max_sents=max_sents)
        lines: list[str] = []
        if fallback_provider:
            lines.append(
                "Note: The configured LLM provider could not be reached, so this response uses the local reference corpus fallback."
            )
        if add_uncertainty_lead:
            lines.append(
                "Based on the retrieved public-health evidence (preliminary information only, not a diagnosis), here is what may help guide your next step:"
            )
        if image_desc:
            lines.append(
                "Note: Any attached image description is uncertain and cannot establish a diagnosis alone; in-person clinical evaluation is recommended for visual skin concerns."
            )
        for sent, p in selected:
            clean = _sanitize_overconfident(sent)
            lines.append(f"- {clean} [{p.passage_id}]")

        # Always close with safe professional-care guidance citing top passage
        top_pid = passages[0].passage_id
        has_care = any(re.search(r"\b(consult|healthcare\s+professional|clinician|medical\s+evaluation|emergency)\b", ln, re.IGNORECASE) for ln in lines[1:])
        if not has_care:
            lines.append(
                f"Because individual risk factors vary, please consult a licensed healthcare professional or pharmacist if symptoms persist, worsen, or involve pregnancy, infants, or chronic illness [{top_pid}]."
            )
        return "\n".join(lines)

    def _researcher_agent_review(
        self,
        query: str,
        draft_text: str,
        passages: list[PassageCandidate],
        check_kg: bool,
        external_llm: bool = False,
    ) -> tuple[list[str], list[str], list[str]]:
        """Researcher agent inspects draft claims for NLI evidence gaps, contradictions, and KG conflicts."""
        nli = get_nli_verifier()
        kg = get_knowledge_graph()
        claims = extract_atomic_claims(draft_text)
        notes: list[str] = []
        bad_claims: list[str] = []
        safe_additions: list[str] = []

        for c in claims:
            nv = nli.verify_claim(c.claim_text, c.claim_type, passages, c.supporting_passage_ids)
            if nv.verdict == "contradicted":
                notes.append(f"NLI contradiction on {c.claim_type} claim: {nv.reason}")
                bad_claims.append(c.claim_text)
            elif not external_llm and nv.verdict == "unresolved" and c.claim_type in {"dosage", "urgency"}:
                notes.append(f"Unverified high-stakes {c.claim_type} claim requires removal or qualification.")
                bad_claims.append(c.claim_text)

            if check_kg:
                kgr = kg.check_claim(c.claim_text, query_context=query)
                if kgr.overall_status == "conflicting":
                    detail = kgr.checks[0]["conflict_details"] if kgr.checks else "KG conflict detected."
                    notes.append(f"KG conflict detected: {detail}")
                    bad_claims.append(c.claim_text)
                    # Add explicit evidence-grounded safety note from matching passage if present
                    for p in passages:
                        if re.search(r"\b(avoid|do\s+not|never|not\s+recommended|contraindicated)\b", p.passage_text, re.IGNORECASE):
                            for s in _split_evidence_sentences(p.passage_text):
                                if re.search(r"\b(avoid|do\s+not|never|not\s+recommended)\b", s, re.IGNORECASE):
                                    safe_additions.append(f"- {s} [{p.passage_id}]")
                                    break
                            break

        return notes, list(dict.fromkeys(bad_claims)), list(dict.fromkeys(safe_additions))

    def _resolver_agent_revise(
        self,
        draft_text: str,
        bad_claims: list[str],
        safe_additions: list[str],
    ) -> str:
        """Resolver agent removes conflicting/unverified claims and appends evidence-grounded cautions."""
        bad_lowers = {b.lower()[:55] for b in bad_claims}
        kept_lines: list[str] = []
        for line in draft_text.splitlines():
            stripped = re.sub(r"^(?:[-*•]+|\d+[.)])\s+", "", line).strip()
            plain = re.sub(r"\[[PMER]\d{3}\]", "", stripped).strip().lower()[:55]
            if any(b in plain or plain in b for b in bad_lowers if b):
                continue
            kept_lines.append(line)
        for add in safe_additions:
            if add.lower()[:60] not in "\n".join(kept_lines).lower():
                kept_lines.append(add)
        return "\n".join(kept_lines)

    def generate(
        self,
        query: str,
        passages: list[PassageCandidate],
        config_id: str = "C6",
        image_desc: str | None = None,
    ) -> GenerationResult:
        # C0: No-retrieval baseline (explicitly warns it lacks evidence retrieval)
        if config_id == "C0":
            text = (
                "Baseline mode (C0) without evidence retrieval: General health information cannot be "
                "verified against authoritative sources in this mode. Common symptoms vary widely across "
                "individuals, so consider rest, hydration when appropriate, and consulting a licensed "
                "healthcare professional for safe, personalized advice."
            )
            return GenerationResult(response_text=text, citations=[], strategy="no_retrieval_baseline")

        # C7: Single-agent self-consistency generation (generate multiple candidates & pick highest agreement)
        if config_id == "C7":
            k = max(2, self.settings.self_consistency_samples)
            candidates: list[str] = []
            backend_label = "local_grounded:grounded-evidence-synthesizer-v1"
            used_fallback = False
            fallback_reason: str | None = None

            if passages:
                temps = [0.0, 0.2, 0.4][:k]
                for t in temps:
                    llm_res = self._call_external_llm(query, passages, image_desc, temperature=t)
                    if llm_res.text:
                        candidates.append(_normalize_citation_tags(llm_res.text))
                        backend_label = f"{llm_res.provider}:{llm_res.model}"
                    elif llm_res.used_fallback:
                        used_fallback = True
                        fallback_reason = llm_res.error
                        break

            if len(candidates) < 2:
                candidates = [
                    self._draft_local_grounded(query, passages, image_desc=image_desc, max_sents=4, add_uncertainty_lead=True),
                    self._draft_local_grounded(query, passages, image_desc=image_desc, max_sents=5, add_uncertainty_lead=True),
                    self._draft_local_grounded(query, passages, image_desc=image_desc, max_sents=6, add_uncertainty_lead=True),
                ][:k]
                backend_label = "local_grounded:grounded-evidence-synthesizer-v1"

            nli = get_nli_verifier()
            best_text = candidates[0]
            best_score = -1.0
            for idx, cand in enumerate(candidates):
                claims = extract_atomic_claims(cand)
                cand_toks = set(tokenize(cand))
                agree = 0.0
                for jdx, other in enumerate(candidates):
                    if idx == jdx:
                        continue
                    o_toks = set(tokenize(other))
                    union = len(cand_toks | o_toks) or 1
                    agree += len(cand_toks & o_toks) / union
                agree /= max(len(candidates) - 1, 1)
                supported = sum(
                    1
                    for c in claims
                    if nli.verify_claim(c.claim_text, c.claim_type, passages, c.supporting_passage_ids).verdict == "supported"
                )
                entail_ratio = supported / max(len(claims), 1)
                total = 0.55 * entail_ratio + 0.45 * agree
                if total > best_score:
                    best_score = total
                    best_text = cand
            return GenerationResult(
                response_text=best_text,
                citations=self._build_citation_list(passages, best_text),
                revision_count=0,
                strategy="C7_self_consistency",
                researcher_notes=[f"Selected best of {len(candidates)} self-consistency drafts (score={best_score:.3f})."],
                backend_used=backend_label,
                used_fallback=used_fallback,
                fallback_reason=fallback_reason,
            )

        # Try active plug-and-play LLM provider even if passages is empty (answers honestly with no fake citations)
        llm_res = self._call_external_llm(query, passages, image_desc)
        if llm_res.text is not None:
            llm_res.text = _normalize_citation_tags(llm_res.text)
        backend_label = f"{llm_res.provider}:{llm_res.model}"

        if llm_res.text is not None and config_id in {"C1", "C2", "C3", "C4"}:
            return GenerationResult(
                response_text=llm_res.text,
                citations=self._build_citation_list(passages, llm_res.text),
                strategy=f"external_llm_{llm_res.provider}_{config_id}",
                backend_used=backend_label,
                used_fallback=False,
            )

        draft = (
            llm_res.text
            if llm_res.text is not None
            else self._draft_local_grounded(
                query,
                passages,
                image_desc=image_desc,
                max_sents=5,
                fallback_provider=llm_res.error if llm_res.used_fallback else None,
            )
        )

        # C5 & C6: Multi-agent Researcher + Resolver with bounded revision cycles
        if config_id in {"C5", "C6"}:
            check_kg = config_id == "C6"
            all_notes: list[str] = []
            revisions = 0
            using_external = llm_res.text is not None
            for _ in range(self.settings.max_revision_cycles):
                notes, bad_claims, additions = self._researcher_agent_review(
                    query, draft, passages, check_kg=check_kg, external_llm=using_external
                )
                if not bad_claims and not additions:
                    break
                all_notes.extend(notes)
                revised = self._resolver_agent_revise(draft, bad_claims, additions)
                if revised.strip() == draft.strip():
                    break
                draft = revised
                revisions += 1
            return GenerationResult(
                response_text=draft,
                citations=self._build_citation_list(passages, draft),
                revision_count=revisions,
                strategy=f"{config_id}_researcher_resolver",
                researcher_notes=all_notes,
                backend_used=backend_label,
                used_fallback=llm_res.used_fallback,
                fallback_reason=llm_res.error,
            )

        # C1, C2, C3, C4: Direct evidence-grounded generation
        return GenerationResult(
            response_text=draft,
            citations=self._build_citation_list(passages, draft),
            revision_count=0,
            strategy=f"{config_id}_grounded_direct",
            backend_used=backend_label,
            used_fallback=llm_res.used_fallback,
            fallback_reason=llm_res.error,
        )


_gen_singleton: ResponseGenerator | None = None


def get_generator() -> ResponseGenerator:
    global _gen_singleton
    if _gen_singleton is None:
        _gen_singleton = ResponseGenerator()
    return _gen_singleton
