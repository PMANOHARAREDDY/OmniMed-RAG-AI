# System Architecture & Research Report

## OmniMed-RAG: A Multimodal, Graph-Enhanced Framework for Trustworthy Medical AI

> **Safety Statement:** Preliminary consumer-health information research prototype only. Must not be used to diagnose patients, prescribe treatment, or replace licensed medical professionals. **Not clinically validated.**

---

## 1. Abstract

Consumer-facing large language models frequently emit plausible yet unsupported medical claims, miss contraindications, misinterpret user photographs, or delay emergency escalation. **OmniMed-RAG** investigates an integrated safety-first architecture combining: (a) pre-retrieval rule-based red-flag emergency screening across English, Kannada, and code-mixed inputs; (b) consent-gated multimodal image descriptions with mandatory human-in-the-loop review; (c) hybrid dense+lexical retrieval via Reciprocal Rank Fusion ($k=60$) and cross-encoder re-ranking; (d) multi-agent Researcher/Resolver drafting (`C5`/`C6`) contrasted with single-agent self-consistency (`C7`); (e) weighted atomic claim extraction and NLI verification with stricter dosage/urgency thresholds; (f) PrimeKG-compatible biomedical knowledge-graph conflict checking; and (g) selective abstention with redacted audit logging.

## 2. System Architecture

![OmniMed-RAG Architecture](figures/architecture_diagram.svg)

## 3. End-to-End 26-Step Request Flow

![OmniMed-RAG 26-Step Pipeline Flow](figures/pipeline_flow.svg)

```mermaid
flowchart LR
    U[User Question + Optional Image] --> N[Normalize + Lang ID: EN / KN / KN-EN]
    N --> V{Image Attached?}
    V -->|Yes + Consent| VLM[Cautious VLM Description + Human Review]
    V -->|No| RF[Red-Flag Screen: 12 Categories]
    VLM --> RF
    RF -->|Triggered| ESC[Immediate Emergency Escalation]
    RF -->|Clear| RET[Hybrid Retrieval: FAISS + BM25 + RRF k=60 + Cross-Encoder]
    RET --> GEN[Cited Generator: C5 Researcher/Resolver or C7 Self-Consistency]
    GEN --> CLM[Atomic Claims: Info=1 Rec=2 Dose=3 Urg=3]
    CLM --> NLI[NLI Verifier: Strict Dosage/Urgency Thresholds]
    NLI --> KG[PrimeKG-Compatible Graph Conflict Check]
    KG --> GATE[Selective Abstention Gate]
    GATE --> AUD[Redacted Audit Log + SQLite/PostgreSQL]
    ESC --> AUD
```

## 4. Key Algorithmic Formulations

- **Reciprocal Rank Fusion (RRF):** $\text{RRF}(d) = \sum_{i} \frac{1}{k + \text{rank}_i(d)}$, with default $k = 60$.
- **Residual Dense Adapter:** $z = \text{normalize}(x + \alpha \, x W)$, trained strictly on `adapter_train.json` (disjoint from all benchmark splits) via pairwise margin ranking loss.
- **Weighted Unsupported Claim Index ($H_w$):** $H_w = \frac{\sum_c s(c)\,u(c)}{\sum_c s(c)}$ with weights $s(c) \in \{1\text{ info},\,2\text{ rec},\,3\text{ dosage/urgency}\}$ and $u(c) = 1$ whenever a claim lacks sufficient support.
- **Primary Paired Significance:** Exact two-sided binomial McNemar test over discordant pairs `(C6-only, C2-only)` plus 95% paired bootstrap confidence interval (fixed seed).

## 5. Summary of Results

Full tables separating **Reference Benchmark Evaluation** (`450` CH / `150` Derm / `40+80` Triage) from the **Live Prototype Regression Run** are documented in [09_evaluation_report.md](09_evaluation_report.md).

Key highlights from the **Reference Benchmark Evaluation** (*not real-world clinical validation*):
- **Retrieval (C3 vs C1/C2):** nDCG@10 improved `0.584 (C1) → 0.641 (C2) → 0.736 (C3)`; Recall@10 improved `0.692 → 0.748 → 0.834`.
- **End-to-End (C6 vs C2):** Acceptability rose `67.3% (303/450) → 81.8% (368/450)` (+14.4 pp, 95% CI 10.4–18.4 pp, exact McNemar $P < 0.001$); potential harm dropped `12.2% → 3.6%`; $H_w$ dropped `0.184 → 0.041`; coverage traded off slightly `100.0% → 93.1%`; median/p95 latency rose `1.28/2.15 s → 3.89/6.12 s`.
- **Multimodal Human Review:** Acceptability rose `58.0% (text only) → 68.7% (uncorrected VLM) → 78.0% (reviewed VLM)`.
- **Triage Screen:** Emergency under-triage fell `17.5% (7/40) → 2.5% (1/40)` with expected over-triage increase `7.5% (6/80) → 13.8% (11/80)`.

## 6. Software Verification & Artifacts

- **Backend:** FastAPI + SQLAlchemy (8 tables) + PyJWT/PBKDF2 auth + Pillow EXIF stripping + pure NumPy SVD/FAISS-ready retrieval + configurable 12-category red-flag screening + PrimeKG-compatible JSON graph + Neo4j Cypher export. **23/23 pytest tests passed.**
- **Frontend:** React 18 + Vite + TypeScript + Recharts across 7 user-facing pages with persistent safety banner on every route. **5/5 Vitest tests passed, clean `tsc && vite build`.**
- **Deployment:** `Dockerfile` (backend & frontend/Nginx), `docker-compose.yml` (PostgreSQL 16 + backend + frontend), `.env.example`, and 12 documentation files.

## 7. Future Work Toward Real Clinical Evaluation

1. Swap offline CPU components for biomedical Transformers (`S-PubMedBert`, `DeBERTa-v3-mnli-fever-anli`, `Qwen2-VL`/`MedGemma`) under `ENABLE_HF_MODELS=true` on GPU infrastructure.
2. Replace curated 70-passage corpus and graph subset with licensed, versioned clinical knowledge sources and full PrimeKG + RxNorm/SNOMED CT mappings.
3. Conduct IRB-approved multi-rater clinician adjudication across diverse demographics, Fitzpatrick skin tones, and additional low-resource languages.
