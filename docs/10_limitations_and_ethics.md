# Limitations, Safety Boundaries & Ethical Considerations

## 1. Fundamental Non-Clinical Scope

OmniMed-RAG is an **academic research prototype** intended strictly for preliminary consumer-health information exploration. It is **NOT**:
- A diagnostic medical device or Software as a Medical Device (SaMD).
- A prescribing or personalized dosage calculation engine.
- A substitute for licensed physicians, pharmacists, nurses, or emergency medical services.

Every user-facing page displays a persistent safety disclaimer, and every API response returns an `X-OmniMed-Safety-Notice` header.

## 2. Clear Distinction of Validation Levels

| Tier | What It Represents | Status in This Repository |
|---|---|---|
| **Reference Benchmark Evaluation** | Target protocol tables (450 consumer-health items, 150 derm items, 40 emergency + 80 nonemergency triage vignettes) supplied with the specification. | Reported explicitly as `reported_benchmark_reference`. |
| **Live Prototype Testing** | Automated `pytest`, `vitest`, and `run_evaluation.py` executions over the local curated 70-passage corpus and synthetic fixtures. | Executed & reproduced locally (`live_prototype_run`). |
| **Real-World Clinical Deployment** | Prospective trials, IRB approval, multi-rater clinician adjudication, post-market safety monitoring, and regulatory clearance. | **NOT performed / NOT approved.** |

## 3. Known Technical Limitations

1. **Offline CPU Prototype Models:** Default configuration runs deterministic NumPy TF-IDF/SVD + residual adapter, pairwise lexical-entity-IDF re-ranking, structured clinical NLI, and statistical image feature descriptions so the prototype executes reliably without GPU hardware or large model downloads. Production research experiments should enable `ENABLE_HF_MODELS=true` with biomedical transformers (`S-PubMedBert`, `DeBERTa-v3-mnli`, `BLIP`/`Qwen2-VL`).
2. **Corpus & Knowledge Graph Coverage:** The local corpus (70 passages) and PrimeKG-compatible JSON graph subset cover common consumer-health topics and high-severity OTC/first-aid contraindications. They are **not** exhaustive clinical references like UpToDate, Lexicomp, or full PrimeKG.
3. **Multilingual Coverage:** English, Kannada Unicode (`\u0C80–\u0CFF`), and romanized Kannada–English code-mixed inputs are supported via script detection and curated bilingual glosses/red-flag rules, but complex idioms, typos, and regional dialects may be missed without dedicated multilingual biomedical LLMs.
4. **Image Interpretation Risks:** Skin photographs vary sharply by lighting, camera focus, skin tone (Fitzpatrick scale bias risk), angle, and lack of tactile assessment. Human-in-the-loop review and explicit uncertainty tags reduce—but cannot eliminate—visual misinterpretation risks.
5. **Rule-Based Triage Trade-Off:** Enabling red-flag screening drastically lowers emergency under-triage (17.5% → 2.5% in the reference benchmark) at the expected cost of higher nonemergency over-triage (7.5% → 13.8%). Safety-critical systems intentionally favor sensitivity over specificity.

## 4. Privacy, Security & Equity Safeguards

- **Explicit Consent:** Image uploads are rejected server-side (`400`) without affirmative user consent.
- **Metadata Stripping & Ephemeral Retention:** Uploaded images are re-encoded via Pillow to strip EXIF metadata, stored with UUID filenames, purged after `IMAGE_RETENTION_HOURS`, and can be zero-overwritten & deleted immediately by the user.
- **Audit Redaction:** Emails, phone numbers, ID numbers, and API keys/bearer tokens are redacted before storing `sanitized_query_preview`.
- **Health Literacy & Bias:** Future clinical evaluations must audit performance across skin tones, age groups, pregnancy status, socioeconomic contexts, and low-resource Indian languages (beyond Kannada).
