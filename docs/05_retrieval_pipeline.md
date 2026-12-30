# Retrieval Pipeline Documentation

Implementation: [embeddings.py](../../backend/app/pipeline/embeddings.py), [retrieval.py](../../backend/app/pipeline/retrieval.py), [build_bm25_index.py](../../backend/scripts/build_bm25_index.py), [build_faiss_index.py](../../backend/scripts/build_faiss_index.py), [train_residual_adapter.py](../../backend/scripts/train_residual_adapter.py).

## Corpus

The curated prototype corpus (`backend/data/medical_corpus.json`) contains **70** public-health consumer-health evidence passages across dermatology, infectious disease, medication safety, pediatrics, maternal health, GI, neurology, cardiology, endocrine, respiratory, renal, liver, first aid, oral/eye/ENT, mental health, and English/Kannada bilingual guidance. All sources reference authoritative consumer-health organizations (MedlinePlus, CDC, WHO, NIH, NHS, FDA, DermNet, AHA, ADA).

## Configurations

| Config | Components | Purpose |
|---|---|---|
| **C0** | No retrieval | Baseline to measure ungrounded hallucination risk. |
| **C1** | BM25 (`rank_bm25`, `BM25Okapi`) | Lexical retrieval baseline capturing exact drug/term matches. |
| **C2** | Frozen dense encoder + FAISS (`IndexFlatIP`) | Semantic retrieval baseline capturing paraphrases and synonyms. |
| **C3** | Residual-adapted dense encoder + BM25 + RRF (`k=60`) + Cross-encoder re-ranking | Full hybrid retrieval stack used by C3–C7. |

## Residual Adapter Training & Leakage Prevention

- Disjoint training pairs reside in `backend/data/adapter_train.json`.
- `train_residual_adapter.py` explicitly verifies zero exact query overlap against `consumer_health_450.json` before training.
- Offline residual update: `z = normalize(x + α * (x W))` trained with pairwise margin ranking loss (`margin = 0.25`, L2 regularization).
- When `ENABLE_HF_MODELS=true`, the encoder delegates to Hugging Face SentenceTransformers (default `pritamdeka/S-PubMedBert-MS-MARCO`) and the re-ranker delegates to `cross-encoder/ms-marco-MiniLM-L-6-v2`.

## Reciprocal Rank Fusion (RRF)

Candidate lists from the adapted dense retriever and BM25 lexical retriever are combined using 1-based ranks with default `k = 60`:

$$\text{RRF}(d) = \sum_{i \in \{\text{dense}, \text{bm25}\}} \frac{1}{k + \text{rank}_i(d)}$$

The top `CROSS_ENCODER_TOP_N` (default 20) fused passages are re-scored pairwise by the cross-encoder and sorted descending; top `RETRIEVAL_TOP_K` (default 10) passages are returned with `passage_id`, `source_id`, `source_title`, `source_type`, `source_url`, `rank`, `dense_score`, `bm25_score`, `rrf_score`, and `rerank_score`.
