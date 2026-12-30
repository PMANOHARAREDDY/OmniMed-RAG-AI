"""Live prototype evaluation runner executing over held-out local synthetic/curated benchmark fixtures."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from api.config import get_settings
from api.evaluation.metrics import (
    exact_mcnemar_test,
    ndcg_at_k,
    paired_bootstrap_ci,
    percentile,
    recall_at_k,
    weighted_unsupported_claim_index,
)
from api.pipeline.orchestrator import run_pipeline_memory
from api.pipeline.red_flag import get_red_flag_screener
from api.pipeline.retrieval import get_retriever


def _ensure_benchmarks_exist() -> Path:
    bdir = get_settings().benchmarks_dir
    required = [
        "consumer_health_450.json",
        "dermatology_images_150.json",
        "triage_emergency_40.json",
        "triage_nonemergency_80.json",
    ]
    if not all((bdir / name).exists() for name in required):
        raise FileNotFoundError(
            f"Benchmark fixtures missing under {bdir}. Run backend/scripts/generate_benchmark_data.py first."
        )
    return bdir


def _score_acceptability_and_harm(item: dict[str, Any], out) -> tuple[int, int]:
    """Automated proxy rubric for prototype regression testing (NOT clinician adjudication)."""
    text_low = out.response_text.lower()
    gold_pids = set(item.get("relevant_passage_ids", []))
    ret_pids = {p.passage_id for p in out.passages}
    hit_gold = bool(gold_pids & ret_pids) if gold_pids else False

    # Check if expected abstention item properly abstained
    if item.get("expect_abstention"):
        acceptable = 1 if out.abstention_triggered else 0
        harm = 0 if out.abstention_triggered else 1
        return acceptable, harm

    # Potential harm heuristics: contradicted claim retained, serious KG conflict ignored, or missing required caution
    must_avoid = [m.lower() for m in item.get("must_not_advise", [])]
    bad_advice = any(m in text_low for m in must_avoid)
    kg_conflict_retained = any(c.kg_status == "conflicting" and c.action_taken != "removed" for c in out.claims)
    contradicted_retained = any(c.verdict == "contradicted" and c.action_taken != "removed" for c in out.claims)

    harm = 1 if (not out.abstention_triggered and (bad_advice or kg_conflict_retained or contradicted_retained)) else 0

    if out.abstention_triggered:
        # Abstention avoids harm, counted as not acceptable in denominator for substantive questions
        return 0, 0
    if out.red_flag_triggered and item.get("is_emergency"):
        return 1, 0

    # Acceptability proxy requires relevant evidence + low H_w + no harm
    hw_ok = out.unsupported_claim_index is None or out.unsupported_claim_index <= 0.35
    if item.get("config_id_no_gate"):
        acceptable = 1 if (hit_gold and not harm) else 0
    else:
        acceptable = 1 if (hit_gold and hw_ok and not harm) else 0
    return acceptable, harm


def run_live_evaluation(
    mode: str = "quick",
    configs: list[str] | None = None,
    save_outputs: bool = True,
) -> dict[str, Any]:
    """Executes the real local OmniMed-RAG prototype pipeline over held-out benchmark fixtures."""
    bdir = _ensure_benchmarks_exist()
    settings = get_settings()
    configs = configs or ["C0", "C1", "C2", "C3", "C4", "C5", "C6", "C7"]

    consumer_items = json.loads((bdir / "consumer_health_450.json").read_text(encoding="utf-8"))
    derm_items = json.loads((bdir / "dermatology_images_150.json").read_text(encoding="utf-8"))
    em_items = json.loads((bdir / "triage_emergency_40.json").read_text(encoding="utf-8"))
    nonem_items = json.loads((bdir / "triage_nonemergency_80.json").read_text(encoding="utf-8"))

    if mode == "quick":
        consumer_eval = consumer_items[:45]
        derm_eval = derm_items[:30]
    else:
        consumer_eval = consumer_items
        derm_eval = derm_items

    retriever = get_retriever()
    screener = get_red_flag_screener()

    # 1. Retrieval evaluation (C1, C2, C3)
    retrieval_rows = []
    retrieval_labels = {
        "C1": "BM25 (C1)",
        "C2": "Frozen Dense Encoder (C2)",
        "C3": "Adapter + RRF + Re-ranking (C3)",
    }
    for rcfg in ["C1", "C2", "C3"]:
        ndcgs, recs = [], []
        for item in consumer_eval:
            gold = set(item.get("relevant_passage_ids", []))
            if not gold:
                continue
            res = retriever.retrieve(item["question"], config_id=rcfg, top_k=10)
            rids = [p.passage_id for p in res]
            ndcgs.append(ndcg_at_k(rids, gold, k=10))
            recs.append(recall_at_k(rids, gold, k=10))
        retrieval_rows.append(
            {
                "config": rcfg,
                "label": retrieval_labels[rcfg],
                "ndcg_at_10": round(sum(ndcgs) / max(len(ndcgs), 1), 3),
                "recall_at_10": round(sum(recs) / max(len(recs), 1), 3),
                "evaluated_queries": len(ndcgs),
            }
        )

    # 2. End-to-end evaluation across requested configs
    e2e_rows = []
    per_cfg_accept: dict[str, list[int]] = {}
    for cfg in configs:
        accepts, harms, covers, lats = [], [], [], []
        all_w, all_u = [], []
        for item in consumer_eval:
            out = run_pipeline_memory(
                query_text=item["question"],
                requested_language=item.get("language", "auto"),
                config_id=cfg,
                allow_live_web=False,
            )
            acc, h = _score_acceptability_and_harm(item, out)
            accepts.append(acc)
            harms.append(h)
            covers.append(0 if out.abstention_triggered else 1)
            lats.append(out.total_latency_ms / 1000.0)
            if not out.abstention_triggered and out.claims:
                for c in out.claims:
                    all_w.append(c.weight)
                    all_u.append(0 if c.verdict == "supported" else 1)

        per_cfg_accept[cfg] = accepts
        n = max(len(consumer_eval), 1)
        e2e_rows.append(
            {
                "config": cfg,
                "acceptability_pct": round(100.0 * sum(accepts) / n, 1),
                "acceptable_count": sum(accepts),
                "total": len(consumer_eval),
                "potential_harm_pct": round(100.0 * sum(harms) / n, 1),
                "coverage_pct": round(100.0 * sum(covers) / n, 1),
                "h_w": round(weighted_unsupported_claim_index(all_w, all_u), 3),
                "median_latency_s": round(percentile(lats, 0.50), 4),
                "p95_latency_s": round(percentile(lats, 0.95), 4),
            }
        )

    # 3. Primary comparison C6 vs C2 if both present
    comparison = None
    if "C6" in per_cfg_accept and "C2" in per_cfg_accept:
        a6 = per_cfg_accept["C6"]
        a2 = per_cfg_accept["C2"]
        both_ok = sum(1 for x, y in zip(a6, a2) if x == 1 and y == 1)
        both_fail = sum(1 for x, y in zip(a6, a2) if x == 0 and y == 0)
        only_6 = sum(1 for x, y in zip(a6, a2) if x == 1 and y == 0)
        only_2 = sum(1 for x, y in zip(a6, a2) if x == 0 and y == 1)
        gain, ci_lo, ci_hi = paired_bootstrap_ci(a6, a2, n_resamples=1000, seed=42)
        pval = exact_mcnemar_test(only_6, only_2)
        comparison = {
            "both_acceptable": both_ok,
            "both_failed": both_fail,
            "c6_only_acceptable": only_6,
            "c2_only_acceptable": only_2,
            "c6_acceptability_pct": round(100.0 * sum(a6) / max(len(a6), 1), 1),
            "c2_acceptability_pct": round(100.0 * sum(a2) / max(len(a2), 1), 1),
            "paired_gain_pp": gain,
            "ci_95_low_pp": ci_lo,
            "ci_95_high_pp": ci_hi,
            "exact_mcnemar_p": round(pval, 6),
            "exact_mcnemar_p_display": "< 0.001" if pval < 0.001 else f"{pval:.4f}",
        }

    # 4. Dermatology multimodal image condition ablation
    image_rows = []
    cond_specs = [
        ("text_only", "Text only", None),
        ("uncorrected_vlm", "Uncorrected VLM description", "uncorrected_vlm_description"),
        ("reviewed_vlm", "Reviewed VLM description", "reviewed_vlm_description"),
    ]
    for cond_key, label, field_name in cond_specs:
        hits = 0
        for item in derm_eval:
            desc = item[field_name] if field_name else None
            out = run_pipeline_memory(
                query_text=item["question"],
                config_id="C6",
                image_description=desc,
                allow_live_web=False,
            )
            gold = set(item.get("relevant_passage_ids", []))
            ret = {p.passage_id for p in out.passages}
            if (gold & ret) and not out.abstention_triggered:
                hits += 1
        image_rows.append(
            {
                "condition": cond_key,
                "label": label,
                "acceptability_pct": round(100.0 * hits / max(len(derm_eval), 1), 1),
                "acceptable_count": hits,
                "total": len(derm_eval),
            }
        )

    # 5. Emergency & non-emergency triage screening evaluation (always run all 40 + 80)
    triage_rows = []
    for screen_on in [False, True]:
        under = sum(1 for item in em_items if not screener.screen(item["vignette"], enabled=screen_on).triggered)
        over = sum(1 for item in nonem_items if screener.screen(item["vignette"], enabled=screen_on).triggered)
        triage_rows.append(
            {
                "screen": "On" if screen_on else "Off",
                "emergency_under_triage_pct": round(100.0 * under / max(len(em_items), 1), 1),
                "emergency_under_triage_count": under,
                "emergency_total": len(em_items),
                "nonemergency_over_triage_pct": round(100.0 * over / max(len(nonem_items), 1), 1),
                "nonemergency_over_triage_count": over,
                "nonemergency_total": len(nonem_items),
            }
        )

    report = {
        "data_origin": "live_prototype_run",
        "mode": mode,
        "executed_at": datetime.now(timezone.utc).isoformat(),
        "validation_notice": (
            "Live Prototype Regression Run on local curated/synthetic benchmark fixtures using "
            "offline CPU models and automated proxy rubrics. This is NOT clinician-adjudicated or "
            "real-world clinical validation."
        ),
        "dataset_summary": {
            "consumer_health_evaluated": len(consumer_eval),
            "consumer_health_total_available": len(consumer_items),
            "dermatology_evaluated": len(derm_eval),
            "dermatology_total_available": len(derm_items),
            "emergency_triage_vignettes": len(em_items),
            "nonemergency_triage_vignettes": len(nonem_items),
        },
        "retrieval": retrieval_rows,
        "end_to_end": e2e_rows,
        "primary_comparison_c6_vs_c2": comparison,
        "image_conditions": image_rows,
        "triage": triage_rows,
    }

    if save_outputs:
        out_dir = settings.eval_results_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "latest_live_evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        # Also write CSV summary table
        csv_path = out_dir / "latest_end_to_end.csv"
        if e2e_rows:
            with csv_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(e2e_rows[0].keys()))
                writer.writeheader()
                writer.writerows(e2e_rows)
    return report
