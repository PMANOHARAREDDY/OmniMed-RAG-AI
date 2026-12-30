"""Parallel live authoritative biomedical evidence retrieval (no API key required).

Queries three official public biomedical / consumer-health sources concurrently:
1. NIH MedlinePlus Health Topics (consumer health) -> M001..M004
2. NCBI PubMed E-utilities (peer-reviewed abstracts) -> E001..E004
3. EMBL-EBI Europe PMC (open peer-reviewed abstracts, deduped against PubMed) -> R001..R004

Works with every plug-and-play LLM provider (Gemini, OpenAI, Anthropic, Groq, Ollama, etc.).
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import httpx

from api.config import get_settings
from api.pipeline.retrieval import PassageCandidate, tokenize

_FILLER_WORDS = {
    "safe", "give", "giving", "take", "taking", "good", "bad", "best", "help", "helps",
    "younger", "older", "less", "more", "years", "year", "months", "month", "days", "day",
    "old", "cause", "causes", "mean", "means", "really", "actually", "normally", "usually",
    "home", "care", "mild", "severe", "possible", "symptom", "symptoms", "question",
    "guidance", "advice", "info", "information", "recommended", "recommend", "avoid", "avoided",
    "avoiding", "suspected", "suspect", "potential", "likely", "affect", "affects", "effect",
    "effects", "way", "daily", "every", "regularly", "eat", "eating", "drink", "drinking",
    "health", "healthy", "body", "person", "people", "harm", "harmful", "hurt", "normal",
    "regular", "risk", "risks", "problem", "problems", "issue", "issues", "lot", "lots",
    "many", "much", "make", "makes", "get", "getting", "using", "use", "used", "instead",
    "better", "worse", "long", "term", "side", "type", "types", "kind", "kinds",
}

_NON_CLINICAL_NOISE_RE = re.compile(
    r"\b(maximum residue levels?|import tolerance|folpet|phosphonates?|fungicide|herbicide|pesticide residue|crop yield|soil|harvest|dough rheology|breadmaking|biscuit|cookies?|wheat flour|sensory properties|food packaging|shelf[- ]life|biopolymer|wastewater|nanoparticles? synthesis|adsorption)\b",
    re.IGNORECASE,
)


def build_search_terms(query: str, max_terms: int = 5) -> str:
    toks = [t for t in tokenize(query) if t not in _FILLER_WORDS and not t.isdigit()]
    deduped = list(dict.fromkeys(toks))
    return " ".join(deduped[:max_terms]) or " ".join(tokenize(query)[:4])


def _singularize(word: str) -> str:
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


_MEDICAL_QUERY_HINTS: dict[str, list[str]] = {
    "banana": ["potassium", "fruit", "diet"],
    "bananas": ["potassium", "fruit", "diet"],
    "reliever": ["NSAID", "ibuprofen", "aspirin", "analgesic"],
    "relievers": ["NSAID", "ibuprofen", "aspirin", "analgesic"],
    "painkiller": ["NSAID", "ibuprofen", "aspirin", "analgesic"],
    "painkillers": ["NSAID", "ibuprofen", "aspirin", "analgesic"],
    "milk": ["cow", "infant", "formula", "nutrition"],
    "fever": ["acetaminophen", "paracetamol", "hydration"],
}


def _topic_match_score(title: str, body: str, core_terms: list[str], extra_terms: list[str]) -> float:
    t_low = title.lower()
    b_low = body.lower()
    score = 0.0
    for term in core_terms:
        st = _singularize(term)
        if st in t_low or term in t_low:
            score += 3.0
        elif st in b_low or term in b_low:
            score += 1.2
    for term in extra_terms:
        if term.lower() in t_low:
            score += 1.2
        elif term.lower() in b_low:
            score += 0.5
    return score


def _clean_xml_text(raw: str) -> str:
    no_tags = re.sub(r"<[^>]+>", " ", raw or "")
    return re.sub(r"\s+", " ", no_tags).strip()


def _is_relevant_article(title: str, abstract: str, query: str) -> bool:
    q_low = query.lower()
    if any(w in q_low for w in ("pesticide", "residue", "crop", "soil")):
        return True
    return not _NON_CLINICAL_NOISE_RE.search(f"{title} {abstract[:250]}")


def fetch_medlineplus_passages(query: str, max_results: int = 4, timeout: int = 6) -> list[PassageCandidate]:
    """Queries the free NIH/NLM MedlinePlus Health Topics web service."""
    term = build_search_terms(query, max_terms=4)
    if not term:
        return []
    parts = term.split()
    hint_terms: list[str] = []
    for part in parts:
        hint_terms.extend(_MEDICAL_QUERY_HINTS.get(part, []))
    hint_terms = list(dict.fromkeys(hint_terms))

    attempts: list[str] = [term]
    if len(parts) > 2:
        attempts.append(" ".join(parts[-2:]))
        attempts.append(" ".join(parts[:2]))
    for part in parts:
        attempts.append(_singularize(part))
    for ht in hint_terms[:3]:
        attempts.append(ht)

    seen_urls: set[str] = set()
    out: list[PassageCandidate] = []
    for search_q in dict.fromkeys(attempts):
        if len(out) >= max_results * 2:
            break
        try:
            resp = httpx.get(
                "https://wsearch.nlm.nih.gov/ws/query",
                params={"db": "healthTopics", "term": search_q, "retmax": max_results},
                timeout=timeout,
            )
            if resp.status_code != 200:
                continue
            root = ET.fromstring(resp.text)
            for doc in root.findall(".//document"):
                url = (doc.attrib.get("url") or "").strip()
                if not url or url in seen_urls:
                    continue
                title = ""
                summary = ""
                for content in doc.findall("content"):
                    cname = content.attrib.get("name", "")
                    text = _clean_xml_text("".join(content.itertext()))
                    if cname == "title" and not title:
                        title = text
                    elif cname == "FullSummary" and not summary:
                        summary = text
                    elif cname == "snippet" and not summary:
                        summary = text
                if not summary or not title:
                    continue
                if _topic_match_score(title, summary, parts, hint_terms) <= 0:
                    continue
                seen_urls.add(url)
                if len(summary) > 650:
                    summary = summary[:647].rsplit(" ", 1)[0] + "..."
                idx = len(out) + 1
                out.append(
                    PassageCandidate(
                        passage_id=f"M{idx:03d}",
                        source_id=f"MEDLINEPLUS-LIVE-{idx:03d}",
                        source_title=f"MedlinePlus: {title}",
                        source_type="medlineplus_live",
                        source_url=url,
                        passage_text=summary,
                        domain="live_consumer_health",
                        keywords=parts + hint_terms[:2],
                        rank=idx,
                        rerank_score=_topic_match_score(title, summary, parts, hint_terms),
                    )
                )
        except Exception:
            continue
    out.sort(key=lambda p: p.rerank_score, reverse=True)
    trimmed = out[:max_results]
    for i, p in enumerate(trimmed, start=1):
        p.passage_id = f"M{i:03d}"
        p.source_id = f"MEDLINEPLUS-LIVE-{i:03d}"
        p.rank = i
    return trimmed


def fetch_pubmed_passages(query: str, max_results: int = 4, timeout: int = 7) -> list[PassageCandidate]:
    """Queries the free NCBI/NLM PubMed E-utilities API for peer-reviewed abstracts."""
    term = build_search_terms(query, max_terms=5)
    if not term:
        return []
    parts = term.split()
    hint_terms: list[str] = []
    for part in parts:
        hint_terms.extend(_MEDICAL_QUERY_HINTS.get(part, []))
    hint_terms = list(dict.fromkeys(hint_terms))

    # Build precise [Title/Abstract] boolean queries (avoids unrelated full-text hits)
    search_variants: list[str] = []
    if len(parts) >= 2:
        tiab_all = " AND ".join(f'"{_singularize(p)}"[Title/Abstract]' for p in parts[:3])
        search_variants.append(tiab_all)
        if hint_terms:
            or_hints = " OR ".join(f'"{h}"[Title/Abstract]' for h in hint_terms[:4])
            # Pair strongest anchor term (last or first) with expanded synonyms
            search_variants.append(f'"{_singularize(parts[-1])}"[Title/Abstract] AND ({or_hints})')
            search_variants.append(f'"{_singularize(parts[0])}"[Title/Abstract] AND ({or_hints})')
        search_variants.append(f'"{_singularize(parts[-1])}"[Title/Abstract] AND "{_singularize(parts[0])}"[Title/Abstract]')
    elif len(parts) == 1:
        anchor = _singularize(parts[0])
        if hint_terms:
            or_hints = " OR ".join(f'"{h}"[Title/Abstract]' for h in hint_terms[:4])
            search_variants.append(f'"{anchor}"[Title/Abstract] AND ({or_hints})')
        search_variants.append(f'"{anchor}"[Title/Abstract] AND (diet OR nutrition OR safety OR human OR clinical)[Title/Abstract]')

    ids: list[str] = []
    for sq in dict.fromkeys(search_variants):
        if len(ids) >= max_results + 2:
            break
        try:
            es = httpx.get(
                "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
                params={
                    "db": "pubmed",
                    "term": sq,
                    "retmax": max_results + 2,
                    "retmode": "json",
                    "sort": "relevance",
                },
                timeout=timeout,
            )
            if es.status_code != 200:
                continue
            for pmid in es.json().get("esearchresult", {}).get("idlist", []):
                if pmid not in ids:
                    ids.append(pmid)
        except Exception:
            continue

    if not ids:
        return []

    try:
        ef = httpx.get(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
            params={"db": "pubmed", "id": ",".join(ids[: max_results + 5]), "retmode": "xml"},
            timeout=timeout,
        )
        if ef.status_code != 200:
            return []
        root = ET.fromstring(ef.text)
        out: list[PassageCandidate] = []
        for art in root.findall(".//PubmedArticle"):
            pmid = (art.findtext(".//PMID") or "").strip()
            title_el = art.find(".//ArticleTitle")
            title = _clean_xml_text("".join(title_el.itertext())) if title_el is not None else ""
            abs_parts = [
                _clean_xml_text("".join(a.itertext()))
                for a in art.findall(".//AbstractText")
            ]
            abstract = " ".join(p for p in abs_parts if p).strip()
            if not pmid or not title or not abstract:
                continue
            if not _is_relevant_article(title, abstract, query):
                continue
            rel = _topic_match_score(title, abstract, parts, hint_terms)
            if rel < 1.2:
                continue
            if len(abstract) > 650:
                abstract = abstract[:647].rsplit(" ", 1)[0] + "..."
            out.append(
                PassageCandidate(
                    passage_id=f"E{len(out) + 1:03d}",
                    source_id=f"PMID:{pmid}",
                    source_title=f"PubMed: {title[:180]}",
                    source_type="pubmed_live",
                    source_url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    passage_text=abstract,
                    domain="live_pubmed",
                    keywords=parts,
                    rank=len(out) + 1,
                    rerank_score=rel,
                )
            )
        out.sort(key=lambda p: p.rerank_score, reverse=True)
        trimmed = out[:max_results]
        for i, p in enumerate(trimmed, start=1):
            p.passage_id = f"E{i:03d}"
            p.rank = i
        return trimmed
    except Exception:
        return []


def fetch_europepmc_passages(query: str, max_results: int = 4, timeout: int = 7) -> list[PassageCandidate]:
    """Queries the free EMBL-EBI Europe PMC REST API for peer-reviewed biomedical abstracts."""
    term = build_search_terms(query, max_terms=4)
    if not term:
        return []
    parts = term.split()
    hint_terms: list[str] = []
    for part in parts:
        hint_terms.extend(_MEDICAL_QUERY_HINTS.get(part, []))
    hint_terms = list(dict.fromkeys(hint_terms))

    if hint_terms:
        or_hints = " OR ".join(hint_terms[:4])
        anchor = _singularize(parts[-1]) if len(parts) > 1 else _singularize(parts[0])
        epmc_query = f'TITLE:"{anchor}" AND ({or_hints}) AND HAS_ABSTRACT:y'
    elif len(parts) >= 2:
        epmc_query = f'TITLE_ABS:("{_singularize(parts[0])}" AND "{_singularize(parts[-1])}") AND HAS_ABSTRACT:y'
    else:
        epmc_query = f'TITLE:"{_singularize(parts[0])}" AND HAS_ABSTRACT:y'
    try:
        resp = httpx.get(
            "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
            params={
                "query": epmc_query,
                "format": "json",
                "pageSize": max_results + 5,
                "resultType": "core",
            },
            timeout=timeout,
        )
        if resp.status_code != 200:
            return []
        results = resp.json().get("resultList", {}).get("result", [])
        out: list[PassageCandidate] = []
        for item in results:
            title = _clean_xml_text(item.get("title") or "")
            abstract = _clean_xml_text(item.get("abstractText") or "")
            pmid = str(item.get("pmid") or "").strip()
            pmcid = str(item.get("pmcid") or "").strip()
            doi = str(item.get("doi") or "").strip()
            if not title or not abstract:
                continue
            if not _is_relevant_article(title, abstract, query):
                continue
            rel = _topic_match_score(title, abstract, parts, hint_terms)
            if rel < 1.2:
                continue
            if pmid:
                url = f"https://europepmc.org/article/MED/{pmid}"
                src_id = f"PMID:{pmid}"
            elif pmcid:
                url = f"https://europepmc.org/article/PMC/{pmcid}"
                src_id = f"PMCID:{pmcid}"
            elif doi:
                url = f"https://doi.org/{doi}"
                src_id = f"DOI:{doi}"
            else:
                continue
            if len(abstract) > 650:
                abstract = abstract[:647].rsplit(" ", 1)[0] + "..."
            out.append(
                PassageCandidate(
                    passage_id=f"R{len(out) + 1:03d}",
                    source_id=src_id,
                    source_title=f"Europe PMC: {title[:180]}",
                    source_type="europepmc_live",
                    source_url=url,
                    passage_text=abstract,
                    domain="live_europepmc",
                    keywords=parts,
                    rank=len(out) + 1,
                    rerank_score=rel,
                )
            )
        out.sort(key=lambda p: p.rerank_score, reverse=True)
        trimmed = out[:max_results]
        for i, p in enumerate(trimmed, start=1):
            p.passage_id = f"R{i:03d}"
            p.rank = i
        return trimmed
    except Exception:
        return []


def filter_relevant_local_passages(
    query: str,
    local_passages: list[PassageCandidate],
    min_rerank: float = 0.50,
) -> list[PassageCandidate]:
    """Drops unrelated static local passages whose rerank score & content-term coverage are too weak."""
    q_core = set(build_search_terms(query, max_terms=6).split())
    if not q_core:
        return []
    min_overlap = 0.65 if len(q_core) <= 4 else 0.55
    kept: list[PassageCandidate] = []
    for p in local_passages:
        p_toks = set(tokenize(f"{p.source_title} {' '.join(p.keywords or [])} {p.passage_text}"))
        overlap = len(q_core & p_toks) / len(q_core)
        if p.rerank_score >= min_rerank and overlap >= min_overlap:
            kept.append(p)
        elif p.dense_score >= 0.70 and overlap >= min_overlap:
            kept.append(p)
    return kept


def fetch_live_medical_evidence(query: str, max_per_source: int = 4) -> list[PassageCandidate]:
    """Fetches diverse live MedlinePlus + PubMed + Europe PMC evidence in parallel and deduplicates."""
    settings = get_settings()
    if not settings.enable_live_web_sources:
        return []
    t_out = settings.live_retrieval_timeout_seconds

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_mp = pool.submit(fetch_medlineplus_passages, query, max_per_source, t_out)
        f_pm = pool.submit(fetch_pubmed_passages, query, max_per_source, t_out + 1)
        f_ep = pool.submit(fetch_europepmc_passages, query, max_per_source, t_out + 1)
        mp = f_mp.result()
        pm = f_pm.result()
        ep = f_ep.result()

    # Deduplicate Europe PMC against PubMed by shared PMID or normalized title
    seen_ids = {p.source_id for p in pm}
    seen_titles = {p.source_title.split(": ", 1)[-1].lower()[:70] for p in mp + pm}
    dedup_ep: list[PassageCandidate] = []
    for item in ep:
        norm_title = item.source_title.split(": ", 1)[-1].lower()[:70]
        if item.source_id in seen_ids or norm_title in seen_titles:
            continue
        seen_ids.add(item.source_id)
        seen_titles.add(norm_title)
        item.passage_id = f"R{len(dedup_ep) + 1:03d}"
        dedup_ep.append(item)

    # Round-robin interleave so every source family is fairly represented near the top
    combined: list[PassageCandidate] = []
    for bucket_idx in range(max_per_source):
        for lst in (mp, pm, dedup_ep):
            if bucket_idx < len(lst):
                combined.append(lst[bucket_idx])
    for i, item in enumerate(combined, start=1):
        item.rank = i
    return combined
