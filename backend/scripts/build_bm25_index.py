"""Builds and persists the BM25 lexical index from backend/data/medical_corpus.json."""
from __future__ import annotations

import json
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rank_bm25 import BM25Okapi

from api.config import get_settings
from api.pipeline.embeddings import expand_biomedical_terms
from api.pipeline.retrieval import tokenize


def main() -> None:
    settings = get_settings()
    passages = json.loads(settings.corpus_path.read_text(encoding="utf-8"))
    id_list = [p["passage_id"] for p in passages]
    docs = [
        tokenize(expand_biomedical_terms(f"{p['source_title']} {p.get('domain', '')} {' '.join(p.get('keywords', []))} {p['text']}"))
        for p in passages
    ]
    bm25 = BM25Okapi(docs)
    settings.indexes_dir.mkdir(parents=True, exist_ok=True)
    out = settings.indexes_dir / "bm25_index.pkl"
    with out.open("wb") as f:
        pickle.dump({"id_list": id_list, "bm25": bm25}, f)
    print(f"[BM25] Built and saved index for {len(id_list)} passages -> {out}")


if __name__ == "__main__":
    main()
