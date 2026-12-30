# Test-Case Report — OmniMed-RAG Prototype

> **Validation Scope:** Automated unit, integration, and frontend component tests executed locally against isolated SQLite/upload temp directories and the local CPU prototype pipeline. These are **prototype engineering tests**, not clinical validation.

## Execution Summary

- **Backend (`pytest -v` in `backend/`):** **23 passed, 0 failed** (Python 3.12.10, pytest 8.3.4, 22.41 s)
- **Frontend (`npm test` in `frontend/`):** **5 passed, 0 failed** (Vitest 3.2.7, React Testing Library, 9.55 s)
- **Frontend TypeScript + Build (`tsc && vite build`):** **0 errors, production bundle generated cleanly (`dist/`)**

## Matrix of All 20 Required Test Cases + Additional Checks

| TC # | Required Test Case | Automated Test Function | Result |
|---:|---|---|---|
| 1 | Valid health question submission | `test_01_valid_health_question_submission` | PASS |
| 2 | Invalid empty query | `test_02_invalid_empty_query` | PASS |
| 3 | Optional image upload (with explicit consent check) | `test_03_optional_image_upload` | PASS |
| 4 | Unsupported image format | `test_04_unsupported_image_format` | PASS |
| 5 | Red-flag emergency query | `test_05_red_flag_emergency_query` | PASS |
| 6 | Normal nonemergency query | `test_06_normal_nonemergency_query` | PASS |
| 7 | Dense retrieval (`C2`) | `test_07_dense_retrieval` | PASS |
| 8 | BM25 retrieval (`C1`) | `test_08_bm25_retrieval` | PASS |
| 9 | RRF fusion exact formula (`k = 60`) | `test_09_rrf_fusion` | PASS |
| 10 | Cross-encoder re-ranking (`C3`) | `test_10_cross_encoder_reranking` | PASS |
| 11 | Response generation with citations | `test_11_response_generation_with_citations` | PASS |
| 12 | Atomic claim extraction & weights (1/2/3/3) | `test_12_claim_extraction` | PASS |
| 13 | NLI support detection | `test_13_nli_support_detection` | PASS |
| 14 | NLI contradiction detection | `test_14_nli_contradiction_detection` | PASS |
| 15 | Knowledge-graph conflict detection | `test_15_knowledge_graph_conflict_detection` | PASS |
| 16 | Selective abstention | `test_16_selective_abstention` | PASS |
| 17 | User correction of image description | `test_17_user_correction_of_image_description` | PASS |
| 18 | Audit-log creation & PII redaction | `test_18_audit_log_creation` | PASS |
| 19 | Per-stage latency measurement | `test_19_latency_measurement` | PASS |
| 20 | Evaluation dashboard endpoints & McNemar math | `test_20_evaluation_dashboard_endpoints` | PASS |
| + | Kannada Unicode, code-mixed detection & red flags | `test_multilingual_kannada_and_red_flags` | PASS |
| + | JWT auth registration, `/me`, & secure image deletion | `test_auth_and_image_deletion` | PASS |
| + | nDCG@10, Recall@10, `H_w`, & secret redaction | `test_metrics_formulas` | PASS |

## Frontend Component Tests (`frontend/src/__tests__/App.test.tsx`)

1. Displays persistent medical safety disclaimer on Home page — **PASS**
2. Validates empty question submission on Question page — **PASS**
3. Submits valid question via API client — **PASS**
4. Renders claim verification, evidence passages, and response label on Results page — **PASS**
5. Renders Evaluation Dashboard reference benchmark tables, C6 vs C2 contingency matrix (`287`, `P < 0.001`) — **PASS**

## Defects Caught & Resolved During Testing

1. **NumPy boolean mask indexing in `vision.py`:** `outer = arr[outer_mask]` produces shape `(N, 3)`; fixed `outer[:, :, 0]` → `outer[:, 0]`.
2. **NLI neutral-passage false contradiction penalty:** Unrelated uncited passages previously contributed a default `0.25` contradiction score, exceeding the recommendation threshold (`0.22`) even when entailment was `0.97`. Fixed so neutral non-overlapping text yields low contradiction (`≤ 0.14`) and uncited passages override only on active contradictions (`≥ 0.65`).
3. **Meta-framing boilerplate extraction in `claims.py`:** Excluded intro UI framing lines from atomic claim scoring so `H_w` measures clinical content strictly.
4. **Windows Smart App Control DLL compatibility:** Replaced `scikit-learn` TF-IDF/SVD with pure NumPy SVD and configured `@rollup/wasm-node` override in `frontend/package.json`.
