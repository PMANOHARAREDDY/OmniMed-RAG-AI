"""Trains the residual dense adapter strictly on backend/data/adapter_train.json (disjoint from benchmarks)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from api.config import get_settings
from api.pipeline.embeddings import BiomedicalDenseEncoder


def main() -> None:
    settings = get_settings()
    passages = json.loads(settings.corpus_path.read_text(encoding="utf-8"))
    texts = [
        f"{p['source_title']} {p.get('domain', '')} {' '.join(p.get('keywords', []))} {p['text']}"
        for p in passages
    ]
    pmap = {p["passage_id"]: t for p, t in zip(passages, texts)}

    train_payload = json.loads(settings.adapter_train_path.read_text(encoding="utf-8"))
    # Verify disjointness note if benchmark file exists
    bfile = settings.benchmarks_dir / "consumer_health_450.json"
    if bfile.exists():
        train_qs = {p["query"].strip().lower() for p in train_payload.get("pairs", [])}
        bench_qs = {item["question"].strip().lower() for item in json.loads(bfile.read_text(encoding="utf-8"))}
        overlap = train_qs & bench_qs
        if overlap:
            raise RuntimeError(f"DATA LEAKAGE DETECTED! Overlapping train/benchmark queries: {overlap}")

    enc = BiomedicalDenseEncoder()
    enc.fit_on_corpus(texts)
    stats = enc.train_residual_adapter(train_payload.get("pairs", []), pmap, epochs=120, lr=0.08)
    enc.save(settings.indexes_dir)
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
