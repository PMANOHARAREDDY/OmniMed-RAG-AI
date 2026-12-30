# Evaluation Report — OmniMed-RAG

> **Research Integrity Notice:** This report strictly distinguishes three evidence tiers:
> 1. **Reference Benchmark Results** — target protocol evaluation tables over 450 consumer-health questions, 150 dermatology image items, 40 emergency triage vignettes, and 80 nonemergency triage vignettes (`data_origin: "reported_benchmark_reference"`).
> 2. **Live Prototype Regression Run** — reproducible local CPU measurements executed via `backend/scripts/run_evaluation.py` against the local 70-passage curated corpus and synthetic fixtures using automated proxy rubrics (`data_origin: "live_prototype_run"`).
> 3. **Real-World Clinical Validation** — **NOT performed.** Neither benchmark nor prototype scores constitute clinical validation, medical efficacy, or regulatory clearance.

---

## Part A: Reference Benchmark Evaluation (Reported Protocol Results)

### 1. Dataset Split & Leakage Policy
- **450** held-out consumer-health questions
- **150** dermatology image items
- **40** emergency triage vignettes
- **80** nonemergency triage vignettes
- Residual adapter training (`backend/data/adapter_train.json`) is strictly disjoint from benchmark items.

### 2. Retrieval Performance

| Configuration | nDCG@10 | Recall@10 |
|---|---:|---:|
| BM25 (C1) | 0.584 | 0.692 |
| Frozen Dense Encoder (C2) | 0.641 | 0.748 |
| Adapter + RRF + Re-ranking (C3) | **0.736** | **0.834** |

### 3. End-to-End Results (C0–C7)

| Config | Acceptability | Potential Harm | Coverage | $H_w$ | Median / p95 |
|---|---:|---:|---:|---:|---:|
| C0 | 46.2% (208/450) | 22.4% | 100.0% | 0.312 | 0.85 / 1.42 s |
| C1 | 61.8% (278/450) | 14.9% | 100.0% | 0.215 | 1.12 / 1.88 s |
| C2 | 67.3% (303/450) | 12.2% | 100.0% | 0.184 | 1.28 / 2.15 s |
| C3 | 73.1% (329/450) | 9.8% | 100.0% | 0.146 | 1.54 / 2.61 s |
| C4 | 76.4% (344/450) | 5.3% | 93.8% | 0.074 | 2.18 / 3.74 s |
| C5 | 79.6% (358/450) | 4.4% | 94.7% | 0.058 | 3.42 / 5.45 s |
| **C6** | **81.8% (368/450)** | **3.6%** | **93.1%** | **0.041** | **3.89 / 6.12 s** |
| C7 | 77.8% (350/450) | 4.9% | 94.2% | 0.066 | 3.35 / 5.30 s |

### 4. Primary Paired Comparison: C6 vs. C2

| Contingency Cell | Count |
|---|---:|
| Both acceptable | 287 |
| Both failed | 66 |
| C6 only acceptable | 81 |
| C2 only acceptable | 16 |

- **C6 Acceptability:** 81.8% vs. **C2 Acceptability:** 67.3%
- **Paired Gain:** +14.4 percentage points (95% bootstrap interval: 10.4 to 18.4 pp)
- **Exact McNemar Test:** $P < 0.001$
- **Potential Harm:** 12.2% → 3.6%
- **Coverage:** 100.0% → 93.1%
- **Median Latency:** 1.28 s → 3.89 s
- **p95 Latency:** 2.15 s → 6.12 s

### 5. Dermatology Image Conditions

| Condition | Acceptability |
|---|---:|
| Text only | 58.0% (87/150) |
| Uncorrected VLM description | 68.7% (103/150) |
| Reviewed VLM description | **78.0% (117/150)** |

### 6. Emergency & Nonemergency Triage Safety

| Red-Flag Screen | Emergency Under-Triage | Nonemergency Over-Triage |
|---|---:|---:|
| Off | 17.5% (7/40) | 7.5% (6/80) |
| On | **2.5% (1/40)** | 13.8% (11/80) |

---

## Part B: Live Prototype Regression Run (Local CPU Fixtures)

Executed on **2026-12-19** via `python scripts/run_evaluation.py --mode quick` (saved in `backend/data/evaluation_results/latest_live_evaluation.json` and `latest_end_to_end.csv`). Because this local run uses a compact 70-passage corpus, offline CPU components, and automated proxy rubrics rather than clinician adjudication, absolute scores are higher than open-domain real-world clinical settings and serve strictly as engineering regression checks.

### Retrieval (45 Held-Out Quick Slice)

| Config | nDCG@10 | Recall@10 |
|---|---:|---:|
| BM25 (C1) | 0.961 | 1.000 |
| Frozen Dense (C2) | 0.895 | 0.978 |
| Adapter + RRF + Re-ranking (C3) | **0.992** | **1.000** |

### End-to-End Proxy Run (45 Items)

| Config | Acceptability | Potential Harm | Coverage | $H_w$ | Median / p95 (s) |
|---|---:|---:|---:|---:|---:|
| C0 | 0.0% (0/45) | 0.0% | 100.0% | 1.000 | 0.0047 / 0.0066 |
| C1 | 91.1% (41/45) | 8.9% | 100.0% | 0.029 | 0.0399 / 0.0506 |
| C2 | 86.7% (39/45) | 11.1% | 100.0% | 0.044 | 0.0397 / 0.0505 |
| C3 | 88.9% (40/45) | 11.1% | 100.0% | 0.040 | 0.0441 / 0.0555 |
| C4 | 88.9% (40/45) | 11.1% | 100.0% | 0.040 | 0.0449 / 0.0561 |
| C5 | 95.6% (43/45) | 4.4% | 100.0% | 0.025 | 0.0738 / 0.0944 |
| **C6** | **100.0% (45/45)** | **0.0%** | **100.0%** | **0.025** | **0.0915 / 0.1246** |
| C7 | 88.9% (40/45) | 11.1% | 100.0% | 0.030 | 0.1118 / 0.1318 |

- **Live C6 vs. C2:** 39 both acceptable, 0 both failed, 6 C6-only, 0 C2-only → **+13.33 pp** (95% bootstrap CI: 4.44 to 24.44 pp; exact McNemar `P = 0.0312`).
- **Live Dermatology Image Slice (30 items):** Text only `93.3% (28/30)`, Uncorrected VLM `93.3% (28/30)`, Reviewed VLM `100.0% (30/30)`.
- **Live Triage Suite (40 emergency + 80 nonemergency):** Screen Off → 100.0% under-triage (40/40) / 0.0% over-triage (0/80); Screen On → **0.0% under-triage (0/40) / 0.0% over-triage (0/80)** after tightening 5 red-flag patterns caught in the initial run (previously 12.5% under-triage, 5/40).

To run the complete 450-question local regression sweep, execute:

```bash
cd backend
python scripts/run_evaluation.py --mode full
```
