"""Biomedical dense encoder with optional Hugging Face SentenceTransformers and residual projection adapter."""
from __future__ import annotations

import math
import pickle
import re
from collections import Counter
from pathlib import Path

import numpy as np

from api.config import get_settings

_TOKEN_RE = re.compile(r"[\w\u0C80-\u0CFF]{2,}", re.UNICODE)


def _l2_normalize(mat: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(mat, axis=1, keepdims=True)
    norms = np.where(norms == 0.0, 1.0, norms)
    return (mat / norms).astype(np.float32)


def _tokenize_tfidf(text: str) -> list[str]:
    toks = _TOKEN_RE.findall(text.lower())
    bigrams = [f"{toks[i]}_{toks[i + 1]}" for i in range(len(toks) - 1)]
    return toks + bigrams

# Lightweight biomedical synonym expansion for semantic alignment in offline CPU mode
_SYNONYM_MAP = {
    "itchy": "pruritus rash eczema hives dermatitis",
    "scaly": "flaky plaque psoriasis tinea ringworm eczema",
    "ring": "ringworm tinea circular fungal",
    "welts": "hives urticaria wheals",
    "blisters": "shingles herpes zoster burn dermatitis",
    "pimples": "acne comedones blackheads whiteheads",
    "fever": "temperature pyrexia jvara viral dengue flu",
    "jvara": "fever viral dengue temperature",
    "headache": "head pain migraine tension tale novu",
    "stomach": "abdominal gastric ulcer reflux gi",
    "acidity": "heartburn acid reflux gerd",
    "diarrhea": "loose stool gastroenteritis dehydration ors",
    "painkiller": "analgesic ibuprofen nsaid acetaminophen paracetamol aspirin",
    "paracetamol": "acetaminophen tylenol dolo crocin liver",
    "tylenol": "acetaminophen paracetamol liver",
    "baby": "infant under 1 year newborn pediatric",
    "child": "children pediatric kid teenager",
    "pregnant": "pregnancy prenatal trimester obstetric garbhini",
    "bp": "blood pressure hypertension sodium",
    "sugar": "glucose diabetes hypoglycemia hba1c",
    "cold": "viral uri common cold runny nose cough",
    "flu": "influenza viral fever cough",
    "burn": "scald thermal skin injury",
    "bite": "snakebite insect sting",
    "rash": "skin patch erythema dermatitis eczema tinea hives",
    "redness": "erythema warm cellulitis rash inflammation",
    "steroid": "corticosteroid hydrocortisone topical",
    "fungal": "tinea ringworm clotrimazole terbinafine antifungal",
    "urinating": "urination dysuria uti bladder urine",
    "sleep": "insomnia sleep hygiene restless",
    "stress": "anxiety worry mental health",
    "worried": "anxiety stress",
    "blood": "bleeding hemorrhage anticoagulant warfarin",
    "kidney": "renal ckd chronic kidney",
    "drowsy": "sedating sedation antihistamine diphenhydramine",
}


def expand_biomedical_terms(text: str) -> str:
    tokens = text.lower().split()
    extras: list[str] = []
    for tok in tokens:
        clean = tok.strip(".,!?;:'\"()[]{}")
        if clean in _SYNONYM_MAP:
            extras.append(_SYNONYM_MAP[clean])
    if extras:
        return f"{text} {' '.join(extras)}"
    return text


class BiomedicalDenseEncoder:
    """Encodes biomedical queries & passages to L2-normalized vectors.

    Default offline mode fits a TF-IDF + TruncatedSVD latent biomedical encoder
    (persisted to indexes/dense_encoder.pkl) and optionally applies a trained
    residual adapter matrix: z = normalize(x + alpha * (x @ W_adapter)).
    When ENABLE_HF_MODELS=true, delegates to SentenceTransformers biomedical encoder.
    """

    def __init__(self, embed_dim: int = 64):
        self.settings = get_settings()
        self.embed_dim = embed_dim
        self.vocab: dict[str, int] | None = None
        self.idf: np.ndarray | None = None
        self.components: np.ndarray | None = None  # shape: (vocab_size, embed_dim)
        self.adapter_weights: np.ndarray | None = None
        self.adapter_alpha: float = 0.45
        self._hf_model = None
        self.backend_name = "local:biomedical-tfidf-svd-v1"

    def _try_load_hf(self):
        if not self.settings.enable_hf_models:
            return None
        if self._hf_model is None:
            try:
                from sentence_transformers import SentenceTransformer

                self._hf_model = SentenceTransformer(self.settings.embedding_model_name)
                self.backend_name = f"hf:{self.settings.embedding_model_name}"
            except Exception:
                return None
        return self._hf_model

    def _build_tfidf_matrix(self, texts: list[str], fit: bool = False) -> np.ndarray:
        tokenized = [_tokenize_tfidf(expand_biomedical_terms(t)) for t in texts]
        if fit:
            df: Counter[str] = Counter()
            for toks in tokenized:
                for tok in set(toks):
                    df[tok] += 1
            # Keep top 4000 terms deterministically
            sorted_terms = sorted(df.items(), key=lambda kv: (-kv[1], kv[0]))[:4000]
            self.vocab = {term: idx for idx, (term, _) in enumerate(sorted_terms)}
            n_docs = len(tokenized)
            self.idf = np.array(
                [math.log((1.0 + n_docs) / (1.0 + df[term])) + 1.0 for term, _ in sorted_terms],
                dtype=np.float32,
            )

        assert self.vocab is not None and self.idf is not None
        mat = np.zeros((len(tokenized), len(self.vocab)), dtype=np.float32)
        for row_idx, toks in enumerate(tokenized):
            counts = Counter(t for t in toks if t in self.vocab)
            for term, cnt in counts.items():
                col = self.vocab[term]
                mat[row_idx, col] = (1.0 + math.log(cnt)) * self.idf[col]
        return _l2_normalize(mat)

    def fit_on_corpus(self, texts: list[str]) -> None:
        mat = self._build_tfidf_matrix(texts, fit=True)
        actual_dim = min(self.embed_dim, max(2, mat.shape[0] - 1), max(2, mat.shape[1] - 1))
        # Exact compact SVD in pure NumPy (zero sklearn DLL dependency)
        _, _, vt = np.linalg.svd(mat.astype(np.float64), full_matrices=False)
        self.components = vt[:actual_dim].T.astype(np.float32)
        self.embed_dim = actual_dim

    def encode_raw(self, texts: list[str]) -> np.ndarray:
        hf = self._try_load_hf()
        if hf is not None:
            vecs = hf.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
            return vecs.astype(np.float32)

        if self.vocab is None or self.idf is None or self.components is None:
            raise RuntimeError("Dense encoder has not been fitted or loaded.")
        mat = self._build_tfidf_matrix(texts, fit=False)
        dense = (mat @ self.components).astype(np.float32)
        return _l2_normalize(dense)

    def encode(self, texts: list[str], use_adapter: bool = False) -> np.ndarray:
        x = self.encode_raw(texts)
        if use_adapter and self.adapter_weights is not None and self.adapter_weights.shape == (x.shape[1], x.shape[1]):
            residual = x @ self.adapter_weights
            adapted = x + self.adapter_alpha * residual
            return _l2_normalize(adapted)
        return x

    def train_residual_adapter(self, pairs: list[dict], passage_map: dict[str, str], epochs: int = 80, lr: float = 0.08) -> dict:
        """Trains a lightweight linear residual adapter W via pairwise hinge/cosine contrastive loss
        strictly on the disjoint adapter_train.json split."""
        if not pairs:
            return {"status": "skipped", "pairs": 0}

        q_texts = [p["query"] for p in pairs]
        pos_texts = [passage_map[p["positive_passage_id"]] for p in pairs if p["positive_passage_id"] in passage_map and p["negative_passage_id"] in passage_map]
        neg_texts = [passage_map[p["negative_passage_id"]] for p in pairs if p["positive_passage_id"] in passage_map and p["negative_passage_id"] in passage_map]
        valid_q = [p["query"] for p in pairs if p["positive_passage_id"] in passage_map and p["negative_passage_id"] in passage_map]

        Q = self.encode_raw(valid_q)
        P = self.encode_raw(pos_texts)
        N = self.encode_raw(neg_texts)
        dim = Q.shape[1]

        W = np.zeros((dim, dim), dtype=np.float32)
        margin = 0.25
        reg = 0.02
        alpha = self.adapter_alpha

        for _ in range(epochs):
            # Residual query adaptation: Q_hat = Q + alpha * Q @ W
            Q_hat = Q + alpha * (Q @ W)
            P_hat = P + alpha * (P @ W)
            N_hat = N + alpha * (N @ W)
            # Cosine proxy using dot products (small step regularization preserves unit-scale)
            s_pos = np.sum(Q_hat * P_hat, axis=1)
            s_neg = np.sum(Q_hat * N_hat, axis=1)
            violations = (margin - (s_pos - s_neg)) > 0
            if not np.any(violations):
                break
            diff = (P[violations] - N[violations])
            grad = -(alpha / max(len(valid_q), 1)) * (Q[violations].T @ diff + diff.T @ Q[violations])
            grad += reg * W
            W -= lr * grad.astype(np.float32)

        # Evaluate margin satisfaction pre vs post adapter on training split only
        Q0, P0, N0 = Q, P, N
        pre_acc = float(np.mean(np.sum(Q0 * P0, axis=1) > np.sum(Q0 * N0, axis=1)))
        self.adapter_weights = W
        Qa = self.encode(valid_q, use_adapter=True)
        Pa = self.encode(pos_texts, use_adapter=True)
        Na = self.encode(neg_texts, use_adapter=True)
        post_acc = float(np.mean(np.sum(Qa * Pa, axis=1) > np.sum(Qa * Na, axis=1)))
        return {
            "status": "trained",
            "pairs": len(valid_q),
            "embed_dim": int(dim),
            "epochs": epochs,
            "train_pairwise_acc_before": round(pre_acc, 4),
            "train_pairwise_acc_after": round(post_acc, 4),
            "split": "adapter_train_only_disjoint_from_benchmarks",
        }

    def save(self, dir_path: Path) -> None:
        dir_path.mkdir(parents=True, exist_ok=True)
        with (dir_path / "dense_encoder.pkl").open("wb") as f:
            pickle.dump(
                {
                    "embed_dim": self.embed_dim,
                    "vocab": self.vocab,
                    "idf": self.idf,
                    "components": self.components,
                    "adapter_alpha": self.adapter_alpha,
                },
                f,
            )
        if self.adapter_weights is not None:
            np.save(dir_path / "residual_adapter.npy", self.adapter_weights)

    def load(self, dir_path: Path) -> bool:
        enc_file = dir_path / "dense_encoder.pkl"
        if not enc_file.exists():
            return False
        with enc_file.open("rb") as f:
            state = pickle.load(f)
        if "vocab" not in state:
            return False
        self.embed_dim = state["embed_dim"]
        self.vocab = state["vocab"]
        self.idf = state["idf"]
        self.components = state["components"]
        self.adapter_alpha = state.get("adapter_alpha", 0.45)
        adapter_file = dir_path / "residual_adapter.npy"
        if adapter_file.exists():
            self.adapter_weights = np.load(adapter_file)
        return True
