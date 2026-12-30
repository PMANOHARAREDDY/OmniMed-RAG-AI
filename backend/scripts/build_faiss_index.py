"""Builds and persists frozen & residual-adapted FAISS dense vector indexes."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np

from api.config import get_settings
from api.pipeline.embeddings import BiomedicalDenseEncoder
from api.pipeline.retrieval import FAISS_AVAILABLE

if FAISS_AVAILABLE:
    import faiss  # type: ignore


def main() -> None:
    settings = get_settings()
    passages = json.loads(settings.corpus_path.read_text(encoding="utf-8"))
    texts = [
        f"{p['source_title']} {p.get('domain', '')} {' '.join(p.get('keywords', []))} {p['text']}"
        for p in passages
    ]
    pmap = {p["passage_id"]: t for p, t in zip(passages, texts)}

    encoder = BiomedicalDenseEncoder()
    encoder.fit_on_corpus(texts)

    # Train residual adapter strictly on disjoint adapter_train.json
    adapter_stats = {}
    if settings.adapter_train_path.exists():
        train_data = json.loads(settings.adapter_train_path.read_text(encoding="utf-8"))
        adapter_stats = encoder.train_residual_adapter(train_data.get("pairs", []), pmap)

    frozen = encoder.encode(texts, use_adapter=False)
    adapted = encoder.encode(texts, use_adapter=True)

    settings.indexes_dir.mkdir(parents=True, exist_ok=True)
    encoder.save(settings.indexes_dir)

    if FAISS_AVAILABLE:
        idx_frozen = faiss.IndexFlatIP(frozen.shape[1])
        idx_frozen.add(np.ascontiguousarray(frozen, dtype=np.float32))
        faiss.write_index(idx_frozen, str(settings.indexes_dir / "faiss_frozen.faiss"))

        idx_adapted = faiss.IndexFlatIP(adapted.shape[1])
        idx_adapted.add(np.ascontiguousarray(adapted, dtype=np.float32))
        faiss.write_index(idx_adapted, str(settings.indexes_dir / "faiss_adapted.faiss"))
        print(f"[FAISS] Saved frozen & adapted indexes (n={len(texts)}, dim={frozen.shape[1]}) -> {settings.indexes_dir}")
    else:
        np.save(settings.indexes_dir / "embeddings_frozen.npy", frozen)
        np.save(settings.indexes_dir / "embeddings_adapted.npy", adapted)
        print(f"[Dense] FAISS unavailable; saved numpy fallback matrices (n={len(texts)}, dim={frozen.shape[1]})")

    meta = {
        "corpus_size": len(texts),
        "embed_dim": int(frozen.shape[1]),
        "faiss_available": FAISS_AVAILABLE,
        "adapter_training": adapter_stats,
    }
    (settings.indexes_dir / "faiss_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
