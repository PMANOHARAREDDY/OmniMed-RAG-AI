# Claim Extraction, NLI Verification & Selective Abstention

Implementation: [claims.py](../../backend/app/pipeline/claims.py), [nli.py](../../backend/app/pipeline/nli.py), [abstention.py](../../backend/app/pipeline/abstention.py).

## 1. Atomic Claim Extraction & Weighting

Generated answers are segmented into atomic factual/advisory sentences (stripping boilerplate meta-framing lines) and classified into four types with clinical-risk weights `s(c)`:

| Claim Type | Weight `s(c)` | Trigger Criteria |
|---|---:|---|
| **Information** | 1 | Descriptive biomedical background or general factual statements. |
| **Recommendation** | 2 | Actionable self-care, avoidance, consultation, or monitoring advice. |
| **Dosage** | 3 | Numeric doses, frequency, or daily limits (`mg`, `mcg`, `g`, `mL`, `tablets`, etc.). |
| **Urgency** | 3 | Emergency, urgent-care, ambulance, stroke, anaphylaxis, or red-flag directives. |

Each extracted claim persists: `claim_text`, `claim_type`, `weight`, `supporting_passage_ids`, `entailment_score`, `contradiction_score`, `kg_status`, `verdict`, and `action_taken` (`retained` | `revised` | `removed`).

## 2. NLI Verification Thresholds

Every claim is verified against cited/retrieved evidence passages. Higher-stakes claims face stricter thresholds:

| Claim Type | Min Entailment | Max Contradiction |
|---|---:|---:|
| Information | 0.52 | 0.28 |
| Recommendation | 0.60 | 0.22 |
| Dosage | 0.74 | 0.14 |
| Urgency | 0.70 | 0.14 |

**Additional hard rules:**
- A claim is marked **`contradicted`** if it conflicts with clinical safety warnings (e.g., aspirin in children/viral fever, ibuprofen in late pregnancy/dengue/ulcer, honey for infants <12 months, antibiotics for viral colds, ice/butter on burns, plain steroids on fungal tinea, tourniquet/suction on snakebite, driving after sedating antihistamines, benzocaine teething gels in infants, or acetaminophen >4,000 mg/day).
- Lack of evidence overlap produces **`unresolved`**, never forced `supported` (and neutral non-overlapping passages do **not** falsely raise contradiction scores).
- Definitive diagnostic assertions (`"you definitely have..."`) or prescription directives (`"I prescribe..."`) are rejected.
- When `ENABLE_HF_MODELS=true`, NLI delegates to Hugging Face `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli`.

## 3. Weighted Unsupported Claim Index ($H_w$)

For scorable substantive responses, let `u(c) = 1` when claim `c` lacks sufficient support (`verdict != "supported"`) and `0` otherwise:

$$H_w = \frac{\sum_c s(c)\,u(c)}{\sum_c s(c)}$$

## 4. Selective Abstention Gate (C4–C7)

The system returns the exact abstention message — *"I could not verify enough reliable evidence to answer this safely. Please consult a qualified healthcare professional."* — whenever any of the following hold:
1. Retrieval returns no passages or relevance falls below the minimum threshold.
2. Attached image description is too uncertain and lacks accompanying text symptom context.
3. Draft output attempts a direct diagnosis or personalized prescription.
4. No verifiable atomic claims can be extracted.
5. A serious knowledge-graph contradiction remains unresolved (`C6`).
6. An unverified or conflicting dosage claim remains.
7. An urgency claim contradicts retrieved evidence.
8. Too little clinical content is directly supported (<45% retained supported claims) or contradictions dominate.

## 5. Final User-Facing Response Labels

`Supported` · `Partially supported` · `Contradicted` · `Unresolved` · `Emergency escalation` · `Abstained`
