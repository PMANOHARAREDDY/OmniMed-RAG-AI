"""Hybrid retrieval pipeline: C1 (BM25), C2 (Frozen Dense + FAISS), C3 (Adapted Dense + BM25 + RRF + Cross-Encoder)."""
from __future__ import annotations

import json
import math
import pickle
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi

from api.config import get_settings
from api.pipeline.embeddings import BiomedicalDenseEncoder, expand_biomedical_terms

try:
    import faiss  # type: ignore
    FAISS_AVAILABLE = True
except Exception:
    faiss = None
    FAISS_AVAILABLE = False

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being", "to", "of",
    "in", "on", "at", "by", "for", "with", "about", "from", "into", "or", "and", "it",
    "this", "that", "these", "those", "i", "my", "me", "we", "you", "your", "he", "she",
    "they", "can", "could", "should", "would", "may", "might", "do", "does", "did",
    "have", "has", "had", "what", "how", "why", "when", "where", "which", "please",
    "tell", "some", "very", "just", "also", "if", "so", "than", "then", "there", "here",
}


def tokenize(text: str) -> list[str]:
    low = text.lower()
    raw = re.findall(r"[\w\u0C80-\u0CFF]{2,}", low)
    return [t for t in raw if t not in _STOPWORDS]


@dataclass
class PassageCandidate:
    passage_id: str
    source_id: str
    source_title: str
    source_type: str
    source_url: str
    passage_text: str
    domain: str = ""
    keywords: list[str] | None = None
    rank: int = 1
    dense_score: float = 0.0
    bm25_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "passage_id": self.passage_id,
            "source_id": self.source_id,
            "source_title": self.source_title,
            "source_type": self.source_type,
            "source_url": self.source_url,
            "passage_text": self.passage_text,
            "rank": self.rank,
            "dense_score": round(float(self.dense_score), 6),
            "bm25_score": round(float(self.bm25_score), 6),
            "rrf_score": round(float(self.rrf_score), 6),
            "rerank_score": round(float(self.rerank_score), 6),
        }


def reciprocal_rank_fusion(ranked_lists: list[list[str]], k: int = 60) -> dict[str, float]:
    """Exact Reciprocal Rank Fusion formula: RRF(d) = sum_i 1 / (k + rank_i(d)).
    Uses 1-based ranks."""
    scores: dict[str, float] = {}
    for rlist in ranked_lists:
        for rank_idx, doc_id in enumerate(rlist, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank_idx)
    return scores


class CrossEncoderReranker:
    """Pairwise cross-encoder re-ranker supporting HF CrossEncoder or deterministic lexical-entity-IDF scorer."""

    def __init__(self, idf_map: dict[str, float] | None = None):
        self.settings = get_settings()
        self.idf_map = idf_map or {}
        self._hf_model = None

    def _try_load_hf(self):
        if not self.settings.enable_hf_models:
            return None
        if self._hf_model is None:
            try:
                from sentence_transformers import CrossEncoder

                self._hf_model = CrossEncoder(self.settings.cross_encoder_model_name)
            except Exception:
                return None
        return self._hf_model

    def score_pairs(self, query: str, candidates: list[PassageCandidate]) -> list[float]:
        if not candidates:
            return []

        hf = self._try_load_hf()
        if hf is not None:
            try:
                pairs = [(query, c.passage_text) for c in candidates]
                raw_scores = hf.predict(pairs)
                return [float(s) for s in raw_scores]
            except Exception:
                pass

        q_expanded = expand_biomedical_terms(query)
        q_tokens = tokenize(query)
        q_exp_tokens = set(tokenize(q_expanded))
        q_set = set(q_tokens)
        q_bigrams = {f"{q_tokens[i]} {q_tokens[i+1]}" for i in range(len(q_tokens) - 1)}

        scores: list[float] = []
        for c in candidates:
            doc_combined = f"{c.source_title} {' '.join(c.keywords or [])} {c.passage_text}"
            d_tokens = tokenize(doc_combined)
            d_set = set(d_tokens)
            d_lower = doc_combined.lower()

            # 1) IDF-weighted exact query token overlap
            idf_total = sum(self.idf_map.get(t, 1.5) for t in q_set) or 1.0
            idf_hit = sum(self.idf_map.get(t, 1.5) for t in q_set if t in d_set)
            exact_idf_ratio = idf_hit / idf_total

            # 2) Expanded synonym overlap
            exp_overlap = len(q_exp_tokens & d_set) / max(len(q_exp_tokens), 1)

            # 3) Bigram / phrase hit bonus
            phrase_hits = sum(1 for bg in q_bigrams if bg in d_lower)
            phrase_score = min(1.0, phrase_hits / max(len(q_bigrams), 1)) if q_bigrams else 0.0

            # 4) Title & keyword match boost
            kw_set = {k.lower() for k in (c.keywords or [])}
            kw_hit = sum(1 for kw in kw_set if kw in query.lower() or any(t in kw for t in q_set))
            kw_score = min(1.0, kw_hit / 3.0)

            # 5) Combine with normalized RRF + dense signal for cross-attention calibration
            raw = (
                0.42 * exact_idf_ratio
                + 0.18 * exp_overlap
                + 0.16 * phrase_score
                + 0.14 * kw_score
                + 0.06 * max(0.0, c.dense_score)
                + 0.04 * min(1.0, c.rrf_score * 30.0)
            )
            # Soft calibration to (0, 1)
            scores.append(round(float(1.0 / (1.0 + math.exp(-5.0 * (raw - 0.30)))), 6))
        return scores


class HybridRetriever:
    """Manages corpus loading, BM25 index, FAISS dense indexes (frozen & adapted), RRF, and re-ranking."""

    def __init__(self, corpus_path: Path | None = None, indexes_dir: Path | None = None):
        self.settings = get_settings()
        self.corpus_path = corpus_path or self.settings.corpus_path
        self.indexes_dir = indexes_dir or self.settings.indexes_dir
        self.passages: list[dict[str, Any]] = []
        self.passage_by_id: dict[str, dict[str, Any]] = {}
        self.id_list: list[str] = []
        self.bm25: BM25Okapi | None = None
        self.encoder = BiomedicalDenseEncoder()
        self.frozen_embeddings: np.ndarray | None = None
        self.adapted_embeddings: np.ndarray | None = None
        self.frozen_faiss = None
        self.adapted_faiss = None
        self.idf_map: dict[str, float] = {}
        self.reranker = CrossEncoderReranker()
        self._load_or_build()

    def _passage_index_text(self, p: dict[str, Any]) -> str:
        kw = " ".join(p.get("keywords", []))
        return f"{p.get('source_title', '')} {p.get('domain', '')} {kw} {p.get('text', '')}"

    def _compute_idf(self, tokenized_docs: list[list[str]]) -> dict[str, float]:
        n_docs = len(tokenized_docs)
        df = Counter()
        for toks in tokenized_docs:
            for t in set(toks):
                df[t] += 1
        return {t: math.log((n_docs + 1.0) / (c + 1.0)) + 1.0 for t, c in df.items()}

    def _build_faiss_index(self, embeddings: np.ndarray):
        if not FAISS_AVAILABLE:
            return None
        dim = embeddings.shape[1]
        index = faiss.IndexFlatIP(dim)
        index.add(np.ascontiguousarray(embeddings, dtype=np.float32))
        return index

    def _load_or_build(self) -> None:
        self.passages = json.loads(self.corpus_path.read_text(encoding="utf-8"))
        self.passage_by_id = {p["passage_id"]: p for p in self.passages}
        self.id_list = [p["passage_id"] for p in self.passages]
        texts = [self._passage_index_text(p) for p in self.passages]
        tokenized_docs = [tokenize(expand_biomedical_terms(t)) for t in texts]
        self.idf_map = self._compute_idf(tokenized_docs)
        self.reranker = CrossEncoderReranker(self.idf_map)

        # Load persisted BM25 if available and matches corpus size
        bm25_path = self.indexes_dir / "bm25_index.pkl"
        if bm25_path.exists():
            try:
                with bm25_path.open("rb") as f:
                    payload = pickle.load(f)
                if payload.get("id_list") == self.id_list:
                    self.bm25 = payload["bm25"]
            except Exception:
                self.bm25 = None
        if self.bm25 is None:
            self.bm25 = BM25Okapi(tokenized_docs)

        # Load persisted dense encoder + adapter if available
        loaded_enc = self.encoder.load(self.indexes_dir)
        if not loaded_enc:
            self.encoder.fit_on_corpus(texts)
            if self.settings.adapter_train_path.exists():
                train_data = json.loads(self.settings.adapter_train_path.read_text(encoding="utf-8"))
                pmap = {p["passage_id"]: self._passage_index_text(p) for p in self.passages}
                self.encoder.train_residual_adapter(train_data.get("pairs", []), pmap)

        self.frozen_embeddings = self.encoder.encode(texts, use_adapter=False)
        self.adapted_embeddings = self.encoder.encode(texts, use_adapter=True)

        # Load FAISS index if present and valid, else construct in-memory
        frozen_path = self.indexes_dir / "faiss_frozen.faiss"
        adapted_path = self.indexes_dir / "faiss_adapted.faiss"
        if FAISS_AVAILABLE:
            if frozen_path.exists():
                try:
                    idx = faiss.read_index(str(frozen_path))
                    if idx.ntotal == len(self.id_list):
                        self.frozen_faiss = idx
                except Exception:
                    pass
            if adapted_path.exists():
                try:
                    idx = faiss.read_index(str(adapted_path))
                    if idx.ntotal == len(self.id_list):
                        self.adapted_faiss = idx
                except Exception:
                    pass
            if self.frozen_faiss is None:
                self.frozen_faiss = self._build_faiss_index(self.frozen_embeddings)
            if self.adapted_faiss is None:
                self.adapted_faiss = self._build_faiss_index(self.adapted_embeddings)

    def _search_bm25(self, query: str) -> dict[str, float]:
        q_tokens = tokenize(expand_biomedical_terms(query))
        if not q_tokens or self.bm25 is None:
            return {pid: 0.0 for pid in self.id_list}
        raw = self.bm25.get_scores(q_tokens)
        return {pid: float(raw[i]) for i, pid in enumerate(self.id_list)}

    def _search_dense(self, query: str, use_adapter: bool = False) -> dict[str, float]:
        q_vec = self.encoder.encode([query], use_adapter=use_adapter)
        idx = self.adapted_faiss if use_adapter else self.frozen_faiss
        emb = self.adapted_embeddings if use_adapter else self.frozen_embeddings
        if idx is not None and FAISS_AVAILABLE:
            scores, indices = idx.search(np.ascontiguousarray(q_vec, dtype=np.float32), len(self.id_list))
            out: dict[str, float] = {}
            for s, i in zip(scores[0], indices[0]):
                if 0 <= i < len(self.id_list):
                    out[self.id_list[i]] = float(s)
            return out
        sims = (emb @ q_vec.T).reshape(-1)
        return {pid: float(sims[i]) for i, pid in enumerate(self.id_list)}

    def _make_candidate(
        self,
        pid: str,
        rank: int,
        dense_score: float = 0.0,
        bm25_score: float = 0.0,
        rrf_score: float = 0.0,
        rerank_score: float = 0.0,
    ) -> PassageCandidate:
        p = self.passage_by_id[pid]
        return PassageCandidate(
            passage_id=pid,
            source_id=p["source_id"],
            source_title=p["source_title"],
            source_type=p["source_type"],
            source_url=p["source_url"],
            passage_text=p["text"],
            domain=p.get("domain", ""),
            keywords=p.get("keywords", []),
            rank=rank,
            dense_score=dense_score,
            bm25_score=bm25_score,
            rrf_score=rrf_score,
            rerank_score=rerank_score,
        )

    def retrieve(
        self,
        query: str,
        config_id: str = "C6",
        top_k: int | None = None,
        rrf_k: int | None = None,
    ) -> list[PassageCandidate]:
        """Run retrieval matching config:
        - C0: no retrieval
        - C1: BM25 only
        - C2: Frozen dense encoder with FAISS
        - C3/C4/C5/C6/C7: Adapted dense + BM25 + RRF (k=60) + Cross-encoder re-ranking
        """
        if config_id == "C0":
            return []

        top_k = top_k or self.settings.retrieval_top_k
        rrf_k = rrf_k or self.settings.rrf_k

        if config_id == "C1":
            bm25_scores = self._search_bm25(query)
            ranked = sorted(self.id_list, key=lambda pid: bm25_scores.get(pid, 0.0), reverse=True)[:top_k]
            return [
                self._make_candidate(pid, rank=i, bm25_score=bm25_scores.get(pid, 0.0))
                for i, pid in enumerate(ranked, start=1)
            ]

        if config_id == "C2":
            dense_scores = self._search_dense(query, use_adapter=False)
            ranked = sorted(self.id_list, key=lambda pid: dense_scores.get(pid, 0.0), reverse=True)[:top_k]
            return [
                self._make_candidate(pid, rank=i, dense_score=dense_scores.get(pid, 0.0))
                for i, pid in enumerate(ranked, start=1)
            ]

        # C3+ : Adapted dense + BM25 + RRF + Cross-Encoder re-ranking
        bm25_scores = self._search_bm25(query)
        dense_scores = self._search_dense(query, use_adapter=True)

        bm25_ranked = sorted(self.id_list, key=lambda pid: bm25_scores.get(pid, 0.0), reverse=True)
        dense_ranked = sorted(self.id_list, key=lambda pid: dense_scores.get(pid, 0.0), reverse=True)

        rrf_scores = reciprocal_rank_fusion([dense_ranked, bm25_ranked], k=rrf_k)
        fused_ranked = sorted(self.id_list, key=lambda pid: rrf_scores.get(pid, 0.0), reverse=True)

        pool_size = max(top_k, self.settings.cross_encoder_top_n)
        pool_ids = fused_ranked[:pool_size]
        candidates = [
            self._make_candidate(
                pid,
                rank=i,
                dense_score=dense_scores.get(pid, 0.0),
                bm25_score=bm25_scores.get(pid, 0.0),
                rrf_score=rrf_scores.get(pid, 0.0),
            )
            for i, pid in enumerate(pool_ids, start=1)
        ]

        rerank_scores = self.reranker.score_pairs(query, candidates)
        for cand, rscore in zip(candidates, rerank_scores):
            cand.rerank_score = rscore

        candidates.sort(key=lambda c: c.rerank_score, reverse=True)
        selected = candidates[:top_k]
        for i, cand in enumerate(selected, start=1):
            cand.rank = i
        return selected

    def save_indexes(self) -> dict[str, Any]:
        self.indexes_dir.mkdir(parents=True, exist_ok=True)
        with (self.indexes_dir / "bm25_index.pkl").open("wb") as f:
            pickle.dump({"id_list": self.id_list, "bm25": self.bm25}, f)
        self.encoder.save(self.indexes_dir)
        saved_faiss = False
        if FAISS_AVAILABLE and self.frozen_faiss is not None and self.adapted_faiss is not None:
            faiss.write_index(self.frozen_faiss, str(self.indexes_dir / "faiss_frozen.faiss"))
            faiss.write_index(self.adapted_faiss, str(self.indexes_dir / "faiss_adapted.faiss"))
            saved_faiss = True
        meta = {
            "corpus_size": len(self.id_list),
            "embed_dim": self.encoder.embed_dim,
            "faiss_available": FAISS_AVAILABLE,
            "faiss_saved": saved_faiss,
            "rrf_k_default": self.settings.rrf_k,
        }
        (self.indexes_dir / "index_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return meta


_retriever_singleton: HybridRetriever | None = None


def get_retriever() -> HybridRetriever:
    global _retriever_singleton
    if _retriever_singleton is None:
        _retriever_singleton = HybridRetriever()
    return _retriever_singleton
